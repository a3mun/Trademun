import json
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel

from api.models import TradingBotPaperPosition, User
from services.trading_bot_paper_engine import PaperUpdate, open_paper_position
from services.trading_bot_paper_orderbook import build_paper_orderbook_snapshot
from services.trading_bot_paper_persistence import create_paper_session, persist_paper_update
from services.trading_bot_paper_close import (
    PaperCloseError,
    close_paper_position_manually,
    preview_paper_position_close,
)


@pytest.fixture
def close_db():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(User(id=921, phone="09120000921", is_active=True))
        db.commit()
        yield db
    engine.dispose()


def _seed_open_position(
    db, *, side="long", quantity="2", fee_rate="0.001", mode="paper",
    enforce_margin_minimum=False,
):
    config = {
        "mode": mode,
        "execution_authorized": False,
        "paper_execution_costs": {
            "fee_rate": fee_rate,
            "exit_slippage_rate": "0.0005",
            "renewal_fee_per_candle": "0",
            "cost_source": "user_estimate",
            "user_confirmed": True,
        },
    }
    paper = create_paper_session(db, user_id=921, initial_equity="1000", config=config)
    stop = "90" if side == "long" else "110"
    targets = [("110", "0.5"), ("120", "0.3"), ("130", "0.2")] if side == "long" else [("90", "0.5"), ("80", "0.3"), ("70", "0.2")]
    position, entry_fill = open_paper_position(
        side=side, entry_price="100", quantity=quantity, stop_loss=stop,
        take_profits=targets, fee_rate=fee_rate,
        margin_usdt="50", leverage=2, risk_profile="conservative",
    )
    update = PaperUpdate(
        position=position,
        fills=(),
        unrealized_gross_pnl=Decimal("0"),
        unrealized_exit_fee=Decimal("0"),
        net_realized_pnl=Decimal("0"),
        net_equity_pnl=-entry_fill.fee,
    )
    saved = persist_paper_update(
        db, user_id=921, session_id=paper.id, symbol="BTCUSDT",
        timeframe="۱۵ دقیقه", position=position, update=update,
        event_key="seed-open-position",
        candle_timestamp=datetime(2026, 12, 12, 8, tzinfo=timezone.utc),
        entry_fill=entry_fill,
        cost_profile_snapshot={
            "version": 1,
            "fee_rate": str(fee_rate),
            "exit_slippage_rate": "0.0005",
            "captured_at": "2026-12-12T08:00:00+00:00",
            "source": "confirmed_session_settings",
            **({
                "market_rules": {
                    "margin_min_notional_usdt": "0.5",
                    "margin_min_notional_enforced": True,
                    "close_amount_step": "0.0000000001",
                }
            } if enforce_margin_minimum else {}),
        },
    )
    return paper, saved["position_id"]


def _snapshot(monkeypatch, *, bid_quantity="10", ask_quantity="10"):
    import services.trading_bot_paper_close as close_service

    payload = {
        "ok": True,
        "source": "nobitex",
        "best_bid": 99,
        "best_ask": 101,
        "bids": [{"price": 99, "quantity": float(bid_quantity)}],
        "asks": [{"price": 101, "quantity": float(ask_quantity)}],
    }
    snapshot = build_paper_orderbook_snapshot(
        "BTC-USD", payload, observed_at=datetime.now(timezone.utc)
    )
    monkeypatch.setattr(close_service, "fetch_nobitex_paper_orderbook", lambda *args, **kwargs: snapshot)


def test_close_preview_quotes_depth_and_does_not_mutate_position(close_db, monkeypatch):
    from sqlmodel import select

    _snapshot(monkeypatch)
    _, position_id = _seed_open_position(close_db, side="long")
    before = close_db.exec(
        select(TradingBotPaperPosition).where(TradingBotPaperPosition.id == position_id)
    ).first()
    before_state = before.state_json
    quote = preview_paper_position_close(
        close_db, user_id=921, position_id=position_id
    )
    after = close_db.exec(
        select(TradingBotPaperPosition).where(TradingBotPaperPosition.id == position_id)
    ).first()

    assert quote["estimated_average_exit_price"] == "99"
    assert quote["best_bid"] == "99"
    assert quote["best_ask"] == "101"
    assert quote["depth_complete"] is True
    assert quote["estimated_filled_quantity"] == "2"
    assert quote["estimated_unfilled_quantity"] == "0"
    assert quote["execution_authorized"] is False
    assert quote["live_order_submitted"] is False
    assert after.status == "open"
    assert after.state_json == before_state


def test_close_preview_reports_partial_available_depth(close_db, monkeypatch):
    _snapshot(monkeypatch, bid_quantity="0.5")
    _, position_id = _seed_open_position(close_db, side="long", quantity="2")
    quote = preview_paper_position_close(
        close_db, user_id=921, position_id=position_id
    )
    assert quote["depth_complete"] is False
    assert quote["estimated_filled_quantity"] == "0.5"
    assert quote["estimated_unfilled_quantity"] == "1.5"


def test_manual_close_uses_entry_time_fee_after_session_settings_change(close_db, monkeypatch):
    _snapshot(monkeypatch)
    paper, position_id = _seed_open_position(close_db, side="long", fee_rate="0.001")
    config = json.loads(paper.config_json)
    config["paper_execution_costs"]["fee_rate"] = "0.02"
    paper.config_json = json.dumps(config)
    close_db.add(paper)
    close_db.commit()
    result = close_paper_position_manually(
        close_db, user_id=921, position_id=position_id,
        idempotency_key="manual-close-request-001",
    )
    assert result["closed"] is True
    assert result["remaining_quantity"] == "0"
    assert result["execution_authorized"] is False
    assert result["live_order_submitted"] is False
    assert Decimal(result["exit_fee_usdt"]) == Decimal("99") * Decimal("2") * Decimal("0.001")


def test_manual_close_exposes_partial_depth_fill(close_db, monkeypatch):
    _snapshot(monkeypatch, bid_quantity="0.5")
    _, position_id = _seed_open_position(close_db, side="long", quantity="2")
    result = close_paper_position_manually(
        close_db, user_id=921, position_id=position_id,
        idempotency_key="manual-close-request-002",
    )
    assert result["closed"] is False
    assert result["filled_quantity"] == "0.5"
    assert result["remaining_quantity"] == "1.5"


def test_manual_close_is_idempotent(close_db, monkeypatch):
    _snapshot(monkeypatch)
    _, position_id = _seed_open_position(close_db)
    args = dict(
        user_id=921, position_id=position_id,
        idempotency_key="manual-close-request-003",
    )
    first = close_paper_position_manually(close_db, **args)
    second = close_paper_position_manually(close_db, **args)
    assert first["created"] is True
    assert second["created"] is False
    assert second["duplicate"] is True


def test_manual_close_rejects_foreign_or_missing_position(close_db, monkeypatch):
    _snapshot(monkeypatch)
    with pytest.raises(PaperCloseError, match="paper_position_not_found"):
        close_paper_position_manually(
            close_db, user_id=921, position_id=9999,
            idempotency_key="manual-close-request-004",
        )

def test_manual_close_duplicate_returns_current_position_state(close_db, monkeypatch):
    _snapshot(monkeypatch, bid_quantity="0.5")
    _, position_id = _seed_open_position(close_db)
    args = dict(
        user_id=921, position_id=position_id,
        idempotency_key="manual-close-request-006",
    )
    first = close_paper_position_manually(close_db, **args)
    second = close_paper_position_manually(close_db, **args)
    assert first["created"] is True
    assert second["duplicate"] is True
    assert second["closed"] is False
    assert second["remaining_quantity"] == first["remaining_quantity"]


def test_manual_close_rejects_non_paper_session(close_db, monkeypatch):
    _snapshot(monkeypatch)
    _, position_id = _seed_open_position(close_db, mode="live")
    with pytest.raises(PaperCloseError, match="paper_session_mode_not_safe"):
        close_paper_position_manually(
            close_db, user_id=921, position_id=position_id,
            idempotency_key="manual-close-request-007",
        )


def test_manual_close_accepts_maximum_configured_fee(close_db, monkeypatch):
    _snapshot(monkeypatch)
    _, position_id = _seed_open_position(close_db, fee_rate="0.1")
    result = close_paper_position_manually(
        close_db, user_id=921, position_id=position_id,
        idempotency_key="manual-close-request-008",
    )
    assert result["closed"] is True


def test_manual_close_short_uses_ask_depth(close_db, monkeypatch):
    _snapshot(monkeypatch, ask_quantity="10")
    _, position_id = _seed_open_position(close_db, side="short", quantity="1")
    result = close_paper_position_manually(
        close_db, user_id=921, position_id=position_id,
        idempotency_key="manual-close-request-005",
    )
    assert result["closed"] is True
    assert result["average_exit_price"] == "101"


def test_close_preview_blocks_partial_depth_below_margin_minimum(close_db, monkeypatch):
    _snapshot(monkeypatch, bid_quantity="0.001")
    _, position_id = _seed_open_position(
        close_db, side="long", quantity="2", enforce_margin_minimum=True
    )
    with pytest.raises(PaperCloseError, match="paper_close_partial_below_exchange_minimum"):
        preview_paper_position_close(close_db, user_id=921, position_id=position_id)


def test_manual_close_blocks_partial_depth_below_margin_minimum(close_db, monkeypatch):
    _snapshot(monkeypatch, bid_quantity="0.001")
    _, position_id = _seed_open_position(
        close_db, side="long", quantity="2", enforce_margin_minimum=True
    )
    with pytest.raises(PaperCloseError, match="paper_close_partial_below_exchange_minimum"):
        close_paper_position_manually(
            close_db,
            user_id=921,
            position_id=position_id,
            idempotency_key="manual-close-below-minimum-01",
        )


def test_manual_close_releases_database_transaction_before_orderbook_request(close_db, monkeypatch):
    import services.trading_bot_paper_close as close_service

    payload = {
        "ok": True,
        "source": "nobitex",
        "best_bid": 99,
        "best_ask": 101,
        "bids": [{"price": 99, "quantity": 10}],
        "asks": [{"price": 101, "quantity": 10}],
    }
    snapshot = build_paper_orderbook_snapshot(
        "BTC-USD", payload, observed_at=datetime.now(timezone.utc)
    )
    _, position_id = _seed_open_position(close_db)

    def fetch_without_db_transaction(*_args, **_kwargs):
        assert not close_db.in_transaction()
        return snapshot

    monkeypatch.setattr(
        close_service, "fetch_nobitex_paper_orderbook", fetch_without_db_transaction
    )
    result = close_paper_position_manually(
        close_db,
        user_id=921,
        position_id=position_id,
        idempotency_key="manual-close-lock-release-01",
    )

    assert result["created"] is True
    assert result["closed"] is True


def test_manual_close_rejects_position_changed_during_orderbook_request(close_db, monkeypatch):
    import services.trading_bot_paper_close as close_service
    from datetime import timedelta
    from sqlmodel import select
    from services.trading_bot_paper_persistence import PaperPersistenceError

    payload = {
        "ok": True,
        "source": "nobitex",
        "best_bid": 99,
        "best_ask": 101,
        "bids": [{"price": 99, "quantity": 10}],
        "asks": [{"price": 101, "quantity": 10}],
    }
    snapshot = build_paper_orderbook_snapshot(
        "BTC-USD", payload, observed_at=datetime.now(timezone.utc)
    )
    _, position_id = _seed_open_position(close_db)

    def concurrent_update(*_args, **_kwargs):
        row = close_db.exec(
            select(TradingBotPaperPosition).where(
                TradingBotPaperPosition.id == position_id
            )
        ).first()
        row.updated_at = row.updated_at + timedelta(seconds=1)
        close_db.add(row)
        close_db.commit()
        return snapshot

    monkeypatch.setattr(
        close_service, "fetch_nobitex_paper_orderbook", concurrent_update
    )
    with pytest.raises(PaperPersistenceError, match="paper_position_changed_during_update"):
        close_paper_position_manually(
            close_db,
            user_id=921,
            position_id=position_id,
            idempotency_key="manual-close-stale-quote-01",
        )
