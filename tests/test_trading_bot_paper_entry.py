import json
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, select

from api.models import User, TradingBotPaperPosition
from services.trading_bot_paper_orderbook import build_paper_orderbook_snapshot
from services.trading_bot_paper_persistence import create_paper_session
from services.trading_bot_paper_entry import (
    PaperEntryError,
    create_confirmed_paper_entry,
    validate_signal_entry_distance,
)


@pytest.fixture
def entry_db():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(User(id=911, phone="09120000911", is_active=True))
        db.commit()
        yield db
    engine.dispose()


def _config(**overrides):
    config = {
        "mode": "paper",
        "execution_authorized": False,
        "risk_settings": {
            "risk_profile": "conservative",
            "allocation_usdt": "700",
            "max_margin_per_trade_usdt": "100",
            "risk_per_trade_pct": "1",
            "max_daily_loss_pct": "3",
            "max_concurrent_positions": 2,
            "max_daily_trades": 5,
            "max_leverage": 3,
            "risk_disclaimer_accepted": True,
        },
        "paper_execution_costs": {
            "fee_rate": "0.0013",
            "exit_slippage_rate": "0.0005",
            "renewal_fee_per_candle": "0",
            "cost_source": "user_estimate",
            "user_confirmed": True,
            "execution_authorized": False,
        },
    }
    config.update(overrides)
    return config


def _mock_dependencies(monkeypatch, *, book_quantity="10"):
    import services.trading_bot_paper_entry as entry

    candidate = {
        "ticker": "BTC-USD",
        "source": "nobitex",
        "market_type": "futures",
        "timeframe": "۱۵ دقیقه",
        "direction": "long",
        "regime": "range",
        "strategy": "swing",
        "risk_profile": "conservative",
        "confidence": 80,
        "price": 100.0,
        "stop_loss": 95.0,
        "take_profit": 115.0,
        "take_profit_levels": {"tp1": 105.0, "tp2": 110.0, "tp3": 115.0},
        "rr_net": 2.5,
        "execution_authorized": False,
    }
    from types import SimpleNamespace
    monkeypatch.setattr(
        entry,
        "get_latest_closed_nobitex_candle",
        lambda *args, **kwargs: SimpleNamespace(closed_at=datetime.now(timezone.utc)),
    )
    monkeypatch.setattr(
        entry, "analyze_bot_symbol",
        lambda *args, **kwargs: {"candidates": [candidate]},
    )
    monkeypatch.setattr(
        entry, "fetch_public_margin_market_catalog",
        lambda **kwargs: {"markets": [{
            "symbol": "BTCUSDT",
            "market_active": True,
            "public_market_gate_passed": True,
            "max_leverage": "10",
            "buy_enabled": True,
            "sell_enabled": True,
        }]},
    )
    from types import SimpleNamespace
    monkeypatch.setattr(
        entry, "fetch_public_market_rules",
        lambda **kwargs: SimpleNamespace(
            min_notional=Decimal("11"),
            amount_step=Decimal("0.000001"),
            price_step=Decimal("0.01"),
        ),
    )

    payload = {
        "ok": True,
        "source": "nobitex",
        "best_bid": 99,
        "best_ask": 101,
        "bids": [{"price": 99, "quantity": 10}],
        "asks": [{"price": 101, "quantity": float(book_quantity)}],
    }
    snapshot = build_paper_orderbook_snapshot(
        "BTC-USD", payload, observed_at=datetime.now(timezone.utc)
    )
    monkeypatch.setattr(entry, "fetch_nobitex_paper_orderbook", lambda *args, **kwargs: snapshot)


def test_paxg_is_never_accepted_as_a_nobitex_margin_paper_market(entry_db):
    with pytest.raises(PaperEntryError, match="unsupported_paper_market"):
        create_confirmed_paper_entry(
            entry_db,
            user_id=911,
            market_symbol="PAXGUSDT",
            timeframe="۱۵ دقیقه",
            leverage=2,
            idempotency_key="paxg-market-rejected-01",
        )


def test_confirmed_paper_entry_rejects_stale_closed_candle(entry_db, monkeypatch):
    import services.trading_bot_paper_entry as entry
    from services.trading_bot_paper_market_data import PaperMarketDataError

    _mock_dependencies(monkeypatch)
    create_paper_session(
        entry_db, user_id=911, initial_equity="1000", config=_config()
    )
    monkeypatch.setattr(
        entry,
        "get_latest_closed_nobitex_candle",
        lambda *args, **kwargs: (_ for _ in ()).throw(PaperMarketDataError("paper_market_data_stale")),
    )
    with pytest.raises(PaperEntryError, match="paper_market_data_stale_or_unavailable"):
        create_confirmed_paper_entry(
            entry_db,
            user_id=911,
            market_symbol="BTCUSDT",
            timeframe="۱۵ دقیقه",
            leverage=1,
            idempotency_key="stale-candle-entry-0001",
        )


def test_confirmed_paper_entry_targets_the_requested_active_session(entry_db, monkeypatch):
    _mock_dependencies(monkeypatch)
    first = create_paper_session(
        entry_db, user_id=911, initial_equity="1000", config=_config()
    )
    first.status = "paused"
    entry_db.add(first)
    entry_db.commit()
    target = create_paper_session(
        entry_db, user_id=911, initial_equity="1000", config=_config()
    )

    result = create_confirmed_paper_entry(
        entry_db,
        user_id=911,
        session_id=target.id,
        market_symbol="BTCUSDT",
        timeframe="۱۵ دقیقه",
        leverage=2,
        idempotency_key="requested-session-entry-001",
        now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
    )

    assert result["created"] is True
    positions = entry_db.exec(select(TradingBotPaperPosition)).all()
    assert len(positions) == 1
    assert positions[0].session_id == target.id
    assert positions[0].session_id != first.id


def test_confirmed_paper_entry_revalidates_and_persists_position(entry_db, monkeypatch):
    _mock_dependencies(monkeypatch)
    import services.trading_bot_paper_entry as entry

    analyzer_calls = []
    original_analyzer = entry.analyze_bot_symbol

    def capture_analyzer(*args, **kwargs):
        analyzer_calls.append(kwargs.copy())
        return original_analyzer(*args, **kwargs)

    monkeypatch.setattr(entry, "analyze_bot_symbol", capture_analyzer)
    paper = create_paper_session(
        entry_db, user_id=911, initial_equity="1000", config=_config()
    )
    result = create_confirmed_paper_entry(
        entry_db,
        user_id=911,
        market_symbol="BTCUSDT",
        timeframe="۱۵ دقیقه",
        leverage=2,
        idempotency_key="request-key-000001",
        now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
    )
    assert result["created"] is True
    assert analyzer_calls == [{
        "timeframes": ["۱۵ دقیقه"],
        "risk_profile": "aggressive",
        "strategy": "swing",
    }]
    assert result["execution_authorized"] is False
    assert result["live_order_submitted"] is False
    assert result["leverage"] == "2"
    assert result["margin_usdt"] != "0"
    assert Decimal(result["notional_usdt"]) == Decimal(result["quantity"]) * Decimal(result["entry_price"])
    assert result["min_order_notional_usdt"] == "0.5"
    assert Decimal(result["options_min_order_reference_usdt"]) == Decimal("11")
    assert result["margin_min_notional_enforced"] is True
    assert Decimal(result["tp_ladder_weighted_net_rr"]) > 0
    expected_margin = Decimal(result["quantity"]) * Decimal(result["entry_price"]) / Decimal("2")
    assert abs(Decimal(result["margin_usdt"]) - expected_margin) < Decimal("0.00000001")
    assert Decimal(result["notional_usdt"]) == Decimal(result["margin_usdt"]) * Decimal("2")
    positions = entry_db.exec(
        select(TradingBotPaperPosition).where(
            TradingBotPaperPosition.user_id == 911,
            TradingBotPaperPosition.session_id == paper.id,
        )
    ).all()
    assert len(positions) == 1
    state = json.loads(positions[0].state_json)
    assert state["risk_profile"] == "conservative"
    assert state["margin_usdt"] == result["margin_usdt"]
    assert state["cost_profile_snapshot"]["market_rules"]["options_min_order_reference_usdt"] == "11"
    assert state["cost_profile_snapshot"]["market_rules"]["margin_min_notional_usdt"] == "0.5"
    assert state["cost_profile_snapshot"]["market_rules"]["margin_min_notional_enforced"] is True
    assert state["cost_profile_snapshot"]["market_rules"]["margin_min_notional_status"] == "user_observed_ui_rule"
    assert state["cost_profile_snapshot"]["market_rules"]["amount_step"] == "0.000001"
    assert state["cost_profile_snapshot"]["margin_constraints"]["personal_limits_checked"] is False
    assert state["cost_profile_snapshot"]["margin_constraints"]["source"] == "public_market_metadata"
    assert state["cost_profile_snapshot"]["margin_constraints"]["market_max_leverage"] == "10"
    assert state["cost_profile_snapshot"]["tp_ladder_weighted_net_rr"] == result["tp_ladder_weighted_net_rr"]


def test_confirmed_paper_entry_is_idempotent(entry_db, monkeypatch):
    _mock_dependencies(monkeypatch)
    create_paper_session(entry_db, user_id=911, initial_equity="1000", config=_config())
    args = dict(
        user_id=911, market_symbol="BTCUSDT", timeframe="۱۵ دقیقه",
        leverage=2, idempotency_key="request-key-000002",
        now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
    )
    first = create_confirmed_paper_entry(entry_db, **args)
    second = create_confirmed_paper_entry(entry_db, **args)
    assert first["created"] is True
    assert second["created"] is False
    assert second["duplicate"] is True
    assert second["position_id"] == first["position_id"]


def test_duplicate_entry_retry_does_not_consume_new_entry_admission_slot(entry_db, monkeypatch):
    _mock_dependencies(monkeypatch)
    create_paper_session(entry_db, user_id=911, initial_equity="1000", config=_config())
    admission_calls = []
    args = dict(
        user_id=911,
        market_symbol="BTCUSDT",
        timeframe="۱۵ دقیقه",
        leverage=2,
        idempotency_key="request-key-admission-0001",
        now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
    )

    first = create_confirmed_paper_entry(
        entry_db, **args,
        before_new_entry=lambda: admission_calls.append("new"),
    )
    retry = create_confirmed_paper_entry(
        entry_db, **args,
        before_new_entry=lambda: admission_calls.append("retry"),
    )

    assert first["created"] is True
    assert retry["duplicate"] is True
    assert retry["position_id"] == first["position_id"]
    assert admission_calls == ["new"]


def test_confirmed_paper_entry_blocks_missing_cost_profile(entry_db, monkeypatch):
    _mock_dependencies(monkeypatch)
    create_paper_session(
        entry_db, user_id=911, initial_equity="1000",
        config={"mode": "paper", "execution_authorized": False},
    )
    with pytest.raises(PaperEntryError, match="paper_risk_settings_required"):
        create_confirmed_paper_entry(
            entry_db, user_id=911, market_symbol="BTCUSDT",
            timeframe="۱۵ دقیقه", leverage=2,
            idempotency_key="request-key-000003",
        )


def test_confirmed_paper_entry_blocks_kill_switch(entry_db, monkeypatch):
    _mock_dependencies(monkeypatch)
    create_paper_session(
        entry_db, user_id=911, initial_equity="1000",
        config=_config(paper_kill_switch_active=True),
    )
    with pytest.raises(PaperEntryError, match="paper_entry_kill_switch_active"):
        create_confirmed_paper_entry(
            entry_db, user_id=911, market_symbol="BTCUSDT",
            timeframe="۱۵ دقیقه", leverage=2,
            idempotency_key="request-key-000004",
        )


def test_confirmed_paper_entry_blocks_insufficient_orderbook_depth(entry_db, monkeypatch):
    _mock_dependencies(monkeypatch, book_quantity="0.1")
    create_paper_session(entry_db, user_id=911, initial_equity="1000", config=_config())
    with pytest.raises(PaperEntryError, match="insufficient_orderbook_depth"):
        create_confirmed_paper_entry(
            entry_db, user_id=911, market_symbol="BTCUSDT",
            timeframe="۱۵ دقیقه", leverage=2,
            idempotency_key="request-key-000005",
            now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
        )

def test_confirmed_paper_entry_fails_closed_when_daily_baseline_unavailable(entry_db, monkeypatch):
    import services.trading_bot_paper_entry as entry

    create_paper_session(entry_db, user_id=911, initial_equity="1000", config=_config())

    def unavailable(*args, **kwargs):
        from services.trading_bot_paper_daily_risk import PaperDailyRiskError
        raise PaperDailyRiskError("paper_session_config_invalid")

    monkeypatch.setattr(entry, "ensure_daily_paper_baseline", unavailable)
    with pytest.raises(PaperEntryError, match="paper_daily_risk_baseline_unavailable"):
        create_confirmed_paper_entry(
            entry_db, user_id=911, market_symbol="BTCUSDT",
            timeframe="۱۵ دقیقه", leverage=2,
            idempotency_key="request-key-000006",
        )


def test_confirmed_paper_short_entry_uses_sell_side_and_bid_depth(entry_db, monkeypatch):
    _mock_dependencies(monkeypatch)
    import services.trading_bot_paper_entry as entry
    candidate = {
        "ticker": "BTC-USD",
        "source": "nobitex",
        "market_type": "futures",
        "timeframe": "۱۵ دقیقه",
        "direction": "short",
        "regime": "range",
        "strategy": "swing",
        "risk_profile": "conservative",
        "confidence": 80,
        "price": 100.0,
        "stop_loss": 105.0,
        "take_profit": 85.0,
        "take_profit_levels": {"tp1": 95.0, "tp2": 90.0, "tp3": 85.0},
        "rr_net": 2.5,
        "execution_authorized": False,
    }
    monkeypatch.setattr(
        entry, "analyze_bot_symbol",
        lambda *args, **kwargs: {"candidates": [candidate]},
    )
    paper = create_paper_session(
        entry_db, user_id=911, initial_equity="1000", config=_config()
    )
    result = create_confirmed_paper_entry(
        entry_db,
        user_id=911,
        market_symbol="BTCUSDT",
        timeframe="۱۵ دقیقه",
        leverage=2,
        idempotency_key="request-key-short-001",
        now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
    )
    assert result["created"] is True
    assert result["side"] == "short"
    assert Decimal(result["entry_price"]) < Decimal("100")
    assert Decimal(result["stop_loss"]) == Decimal("105")


def test_entry_guard_counts_existing_sqlite_position_with_naive_db_timestamp(entry_db, monkeypatch):
    from decimal import Decimal
    from services.trading_bot_paper_engine import PaperUpdate, open_paper_position
    from services.trading_bot_paper_persistence import persist_paper_update

    _mock_dependencies(monkeypatch)
    paper = create_paper_session(
        entry_db, user_id=911, initial_equity="1000", config=_config()
    )
    existing, entry_fill = open_paper_position(
        side="long", entry_price="100", quantity="1", stop_loss="90",
        take_profits=[("110", "0.5"), ("120", "0.3"), ("130", "0.2")],
        margin_usdt="50", leverage=2, risk_profile="conservative",
    )
    existing_update = PaperUpdate(
        position=existing, fills=(),
        unrealized_gross_pnl=Decimal("0"),
        unrealized_exit_fee=Decimal("0"),
        net_realized_pnl=Decimal("0"),
        net_equity_pnl=-entry_fill.fee,
    )
    persist_paper_update(
        entry_db, user_id=911, session_id=paper.id, symbol="ETHUSDT",
        timeframe="۱۵ دقیقه", position=existing, update=existing_update,
        event_key="existing-eth-position",
        candle_timestamp=datetime(2026, 12, 12, 7, 0, tzinfo=timezone.utc),
        entry_fill=entry_fill,
    )
    result = create_confirmed_paper_entry(
        entry_db, user_id=911, market_symbol="BTCUSDT",
        timeframe="۱۵ دقیقه", leverage=2,
        idempotency_key="request-key-with-open-position",
        now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
    )
    assert result["created"] is True



def test_open_position_totals_do_not_hide_old_open_position_behind_history_limit(entry_db):
    from datetime import timedelta
    from api.models import TradingBotPaperPosition
    from services.trading_bot_paper_entry import _open_position_totals

    paper = create_paper_session(
        entry_db, user_id=911, initial_equity="1000", config=_config()
    )
    now = datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc)
    old_open = TradingBotPaperPosition(
        user_id=911, session_id=paper.id, symbol="BTCUSDT", timeframe="15m",
        side="long", status="open", state_json='{"margin_usdt":"25"}',
        opened_at=now - timedelta(days=2),
    )
    recent_closed = [
        TradingBotPaperPosition(
            user_id=911, session_id=paper.id, symbol=f"OLD{i}", timeframe="15m",
            side="long", status="closed", state_json='{"margin_usdt":"0"}',
            opened_at=now - timedelta(hours=1), closed_at=now - timedelta(minutes=30),
        )
        for i in range(1000)
    ]
    entry_db.add(old_open)
    entry_db.add_all(recent_closed)
    entry_db.commit()

    open_count, trades_today, committed = _open_position_totals(
        entry_db, user_id=911, session_id=paper.id, now=now
    )
    assert open_count == 1
    assert trades_today == 1000
    assert committed == Decimal("25")


def test_confirmed_paper_entry_blocks_manual_entry_when_auto_mode_is_enabled(entry_db):
    paper = create_paper_session(
        entry_db,
        user_id=911,
        initial_equity="1000",
        config=_config(paper_auto_entry_enabled=True),
    )
    with pytest.raises(PaperEntryError, match="paper_auto_entry_active_manual_entry_blocked"):
        create_confirmed_paper_entry(
            entry_db,
            user_id=911,
            market_symbol="BTCUSDT",
            timeframe="۱۵ دقیقه",
            leverage=2,
            idempotency_key="manual-entry-blocked-001",
        )


def test_auto_paper_entry_rechecks_bot_entitlement(entry_db, monkeypatch):
    import services.trading_bot_paper_entry as entry
    paper = create_paper_session(
        entry_db,
        user_id=911,
        initial_equity="1000",
        config=_config(
            paper_auto_entry_enabled=True,
            opportunity_preferences={
                "symbols": ["BTCUSDT"],
                "timeframes": ["۱۵ دقیقه"],
                "direction": "both",
            },
        ),
    )
    monkeypatch.setattr(
        entry,
        "analyze_bot_symbol",
        lambda *args, **kwargs: pytest.fail("entitlement must be checked before analysis"),
    )
    with pytest.raises(PaperEntryError, match="paper_bot_subscription_inactive"):
        create_confirmed_paper_entry(
            entry_db,
            user_id=911,
            market_symbol="BTCUSDT",
            timeframe="۱۵ دقیقه",
            leverage=2,
            idempotency_key="auto-entry-entitlement-0001",
            auto_entry=True,
            expected_direction="long",
        )


@pytest.mark.parametrize(
    "market_override,error_code",
    [
        ({"buy_enabled": False}, "market_side_not_verified"),
        ({"buy_enabled": None}, "market_side_not_verified"),
        ({"max_leverage": None}, "paper_market_leverage_unknown"),
    ],
)
def test_confirmed_paper_entry_fails_closed_on_unknown_exchange_constraints(
    entry_db, monkeypatch, market_override, error_code
):
    _mock_dependencies(monkeypatch)
    import services.trading_bot_paper_entry as entry

    market = {
        "symbol": "BTCUSDT",
        "market_active": True,
        "public_market_gate_passed": True,
        "max_leverage": "5",
        "buy_enabled": True,
        "sell_enabled": True,
    }
    market.update(market_override)
    monkeypatch.setattr(
        entry,
        "fetch_public_margin_market_catalog",
        lambda **kwargs: {"markets": [market]},
    )
    create_paper_session(
        entry_db, user_id=911, initial_equity="1000", config=_config()
    )

    with pytest.raises(PaperEntryError, match=error_code):
        create_confirmed_paper_entry(
            entry_db,
            user_id=911,
            market_symbol="BTCUSDT",
            timeframe="۱۵ دقیقه",
            leverage=2,
            idempotency_key="fail-closed-market-constraint",
            now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
        )



@pytest.mark.parametrize(
    ("candidate_direction", "expected_direction"),
    [("long", "short"), ("short", "long")],
)
def test_confirmed_paper_entry_rejects_direction_different_from_scanned_candidate(
    entry_db, monkeypatch, candidate_direction, expected_direction
):
    _mock_dependencies(monkeypatch)
    import services.trading_bot_paper_entry as entry

    original_analyzer = entry.analyze_bot_symbol

    def opposite_direction_analysis(*args, **kwargs):
        result = original_analyzer(*args, **kwargs)
        result["candidates"][0]["direction"] = candidate_direction
        return result

    monkeypatch.setattr(entry, "analyze_bot_symbol", opposite_direction_analysis)
    create_paper_session(
        entry_db,
        user_id=911,
        initial_equity="1000",
        config=_config(),
    )

    with pytest.raises(PaperEntryError, match="paper_candidate_direction_changed"):
        create_confirmed_paper_entry(
            entry_db,
            user_id=911,
            market_symbol="BTCUSDT",
            timeframe="۱۵ دقیقه",
            leverage=2,
            idempotency_key=f"direction-mismatch-{expected_direction}",
            expected_direction=expected_direction,
            now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
        )


def test_confirmed_paper_entry_uses_saved_analysis_profile(entry_db, monkeypatch):
    _mock_dependencies(monkeypatch)
    import services.trading_bot_paper_entry as entry

    paper_config = _config(opportunity_preferences={
        "symbols": ["BTCUSDT"],
        "timeframes": ["۱۵ دقیقه"],
        "direction": "both",
        "analysis_risk_profile": "conservative",
    })
    create_paper_session(
        entry_db,
        user_id=911,
        initial_equity="1000",
        config=paper_config,
    )
    analyzer_calls = []
    original_analyzer = entry.analyze_bot_symbol

    def capture_analyzer(*args, **kwargs):
        analyzer_calls.append(kwargs.copy())
        return original_analyzer(*args, **kwargs)

    monkeypatch.setattr(entry, "analyze_bot_symbol", capture_analyzer)
    result = create_confirmed_paper_entry(
        entry_db,
        user_id=911,
        market_symbol="BTCUSDT",
        timeframe="۱۵ دقیقه",
        leverage=2,
        idempotency_key="saved-analysis-profile-001",
        analysis_risk_profile="conservative",
        now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
    )
    assert result["created"] is True
    assert analyzer_calls == [{
        "timeframes": ["۱۵ دقیقه"],
        "risk_profile": "conservative",
        "strategy": "swing",
    }]


def test_confirmed_paper_entry_blocks_below_observed_margin_minimum(entry_db, monkeypatch):
    _mock_dependencies(monkeypatch)
    config = _config()
    config["risk_settings"]["allocation_usdt"] = "1"
    config["risk_settings"]["max_margin_per_trade_usdt"] = "0.1"
    create_paper_session(
        entry_db, user_id=911, initial_equity="1", config=config
    )
    with pytest.raises(PaperEntryError, match="paper_order_below_exchange_minimum"):
        create_confirmed_paper_entry(
            entry_db,
            user_id=911,
            market_symbol="BTCUSDT",
            timeframe="۱۵ دقیقه",
            leverage=2,
            idempotency_key="below-minimum-order-0001",
            now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
        )


def test_confirmed_paper_entry_persists_exchange_step_rounded_quantity(entry_db, monkeypatch):
    _mock_dependencies(monkeypatch)
    import services.trading_bot_paper_entry as entry
    from types import SimpleNamespace
    monkeypatch.setattr(
        entry, "fetch_public_market_rules",
        lambda **kwargs: SimpleNamespace(
            min_notional=Decimal("1"),
            amount_step=Decimal("0.01"),
            price_step=Decimal("0.01"),
        ),
    )
    paper = create_paper_session(
        entry_db, user_id=911, initial_equity="1000", config=_config()
    )
    result = create_confirmed_paper_entry(
        entry_db,
        user_id=911,
        market_symbol="BTCUSDT",
        timeframe="۱۵ دقیقه",
        leverage=2,
        idempotency_key="rounded-market-quantity-001",
        now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
    )
    assert result["created"] is True
    assert Decimal(result["quantity"]) % Decimal("0.01") == 0


def _enable_read_account_constraints(
    monkeypatch, *, buy_limit="10000", max_leverage="5",
    delegation_max_leverage="10",
):
    import services.trading_bot_paper_entry as entry

    from types import SimpleNamespace
    credential = SimpleNamespace(status="active", permissions_json='["READ"]')
    delegation_levels = (
        ("2", "5", "10")
        if delegation_max_leverage == "10"
        else (str(delegation_max_leverage),)
    )
    class ReadClient:
        def get_delegation_limit(self, symbol):
            assert symbol == "BTCUSDT"
            return {
                "status": "ok",
                "limits": {
                    "buy": [
                        {"leverage": level, "limit": buy_limit}
                        for level in delegation_levels
                    ],
                    "sell": [
                        {"leverage": level, "limit": "10"}
                        for level in delegation_levels
                    ],
                },
            }

    client = ReadClient()
    monkeypatch.setattr(entry, "get_nobitex_credential", lambda *args, **kwargs: credential)
    monkeypatch.setattr(entry, "build_nobitex_client_for_user", lambda *args, **kwargs: client)
    monkeypatch.setattr(
        entry, "fetch_public_margin_market_catalog",
        lambda **kwargs: {
            "markets": [{
                "symbol": "BTCUSDT",
                "market_active": True,
                "public_market_gate_passed": True,
                "max_leverage": max_leverage,
                "buy_enabled": True,
                "sell_enabled": True,
                "pool_status": "active",
            }]
        },
    )
    return client


def test_paper_entry_uses_read_only_account_specific_margin_limits(entry_db, monkeypatch):
    _mock_dependencies(monkeypatch)
    _enable_read_account_constraints(monkeypatch)
    create_paper_session(
        entry_db, user_id=911, initial_equity="1000", config=_config()
    )
    result = create_confirmed_paper_entry(
        entry_db,
        user_id=911,
        market_symbol="BTCUSDT",
        timeframe="۱۵ دقیقه",
        leverage=2,
        idempotency_key="read-account-margin-limits-001",
        now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
    )
    assert result["created"] is True
    assert result["personal_limits_checked"] is True
    assert result["market_constraints_source"] == "authenticated_read_api"
    assert result["personal_delegation_limit"] == "10000"


def test_paper_entry_blocks_when_read_account_delegation_capacity_is_too_small(entry_db, monkeypatch):
    _mock_dependencies(monkeypatch)
    _enable_read_account_constraints(monkeypatch, buy_limit="1")
    create_paper_session(
        entry_db, user_id=911, initial_equity="1000", config=_config()
    )
    with pytest.raises(PaperEntryError, match="paper_user_delegation_capacity_exceeded"):
        create_confirmed_paper_entry(
            entry_db,
            user_id=911,
            market_symbol="BTCUSDT",
            timeframe="۱۵ دقیقه",
            leverage=2,
            idempotency_key="read-account-low-capacity-001",
            now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
        )


def test_paper_entry_blocks_when_account_specific_market_leverage_is_lower(entry_db, monkeypatch):
    _mock_dependencies(monkeypatch)
    _enable_read_account_constraints(
        monkeypatch, max_leverage="5", delegation_max_leverage="1.5"
    )
    create_paper_session(
        entry_db, user_id=911, initial_equity="1000", config=_config()
    )
    with pytest.raises(PaperEntryError, match="paper_account_margin_constraint:leverage_or_delegation_capacity_unavailable"):
        create_confirmed_paper_entry(
            entry_db,
            user_id=911,
            market_symbol="BTCUSDT",
            timeframe="۱۵ دقیقه",
            leverage=2,
            idempotency_key="read-account-low-max-leverage-001",
            now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
        )



def test_paper_entry_allows_10x_when_market_and_read_account_allow_it(entry_db, monkeypatch):
    _mock_dependencies(monkeypatch)
    _enable_read_account_constraints(monkeypatch, buy_limit="10000", max_leverage="10")
    config = _config()
    config["risk_settings"].update({
        "risk_profile": "high_leverage",
        "max_leverage": 10,
        "risk_acknowledged": True,
    })
    create_paper_session(
        entry_db, user_id=911, initial_equity="1000", config=config
    )
    result = create_confirmed_paper_entry(
        entry_db,
        user_id=911,
        market_symbol="BTCUSDT",
        timeframe="۱۵ دقیقه",
        leverage=10,
        idempotency_key="read-account-10x-allowed-001",
        now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
    )
    assert result["created"] is True
    assert result["leverage"] == "10"
    assert result["personal_limits_checked"] is True


def test_paper_entry_rejects_10x_when_market_maximum_is_5x(entry_db, monkeypatch):
    _mock_dependencies(monkeypatch)
    _enable_read_account_constraints(monkeypatch, buy_limit="10000", max_leverage="5")
    config = _config()
    config["risk_settings"].update({
        "risk_profile": "high_leverage",
        "max_leverage": 10,
        "risk_acknowledged": True,
    })
    create_paper_session(
        entry_db, user_id=911, initial_equity="1000", config=config
    )
    with pytest.raises(PaperEntryError, match="requested_leverage_exceeds_market_limit"):
        create_confirmed_paper_entry(
            entry_db,
            user_id=911,
            market_symbol="BTCUSDT",
            timeframe="۱۵ دقیقه",
            leverage=10,
            idempotency_key="read-account-10x-rejected-001",
            now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
        )



def test_paper_entry_rejects_10x_above_public_market_limit_without_account_key(entry_db, monkeypatch):
    _mock_dependencies(monkeypatch)
    import services.trading_bot_paper_entry as entry
    monkeypatch.setattr(
        entry, "fetch_public_margin_market_catalog",
        lambda **kwargs: {"markets": [{
            "symbol": "BTCUSDT",
            "market_active": True,
            "public_market_gate_passed": True,
            "max_leverage": "5",
            "buy_enabled": True,
            "sell_enabled": True,
        }]},
    )
    config = _config()
    config["risk_settings"].update({
        "risk_profile": "high_leverage",
        "max_leverage": 10,
        "risk_acknowledged": True,
    })
    create_paper_session(
        entry_db, user_id=911, initial_equity="1000", config=config
    )
    with pytest.raises(PaperEntryError, match="requested_leverage_exceeds_market_limit"):
        create_confirmed_paper_entry(
            entry_db,
            user_id=911,
            market_symbol="BTCUSDT",
            timeframe="۱۵ دقیقه",
            leverage=10,
            idempotency_key="public-market-10x-rejected-001",
            now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
        )


@pytest.mark.parametrize(
    ("direction", "signal", "stop", "target", "execution"),
    [
        ("long", "100", "95", "105", "101.2"),
        ("short", "100", "105", "95", "98.8"),
    ],
)
def test_signal_entry_distance_accepts_execution_within_quarter_r(
    direction, signal, stop, target, execution,
):
    result = validate_signal_entry_distance(
        direction=direction,
        signal_reference_price=signal,
        execution_reference_price=execution,
        stop_loss=stop,
        first_take_profit=target,
    )
    assert Decimal(result["entry_drift_r"]) == Decimal("0.24")


@pytest.mark.parametrize(
    ("direction", "signal", "stop", "target", "execution"),
    [
        ("long", "100", "95", "105", "101.3"),
        ("short", "100", "105", "95", "98.7"),
    ],
)
def test_signal_entry_distance_rejects_execution_beyond_quarter_r(
    direction, signal, stop, target, execution,
):
    with pytest.raises(PaperEntryError, match="paper_entry_price_drift_exceeded"):
        validate_signal_entry_distance(
            direction=direction,
            signal_reference_price=signal,
            execution_reference_price=execution,
            stop_loss=stop,
            first_take_profit=target,
        )


def test_signal_entry_distance_rejects_price_outside_signal_range():
    with pytest.raises(PaperEntryError, match="paper_entry_price_outside_signal_range"):
        validate_signal_entry_distance(
            direction="long", signal_reference_price="100",
            execution_reference_price="105.1", stop_loss="95",
            first_take_profit="105",
        )


def test_paper_margin_entry_allows_notional_below_generic_options_reference(entry_db, monkeypatch):
    _mock_dependencies(monkeypatch)
    config = _config()
    config["risk_settings"]["allocation_usdt"] = "10"
    config["risk_settings"]["max_margin_per_trade_usdt"] = "5"
    create_paper_session(
        entry_db, user_id=911, initial_equity="10", config=config
    )
    result = create_confirmed_paper_entry(
        entry_db,
        user_id=911,
        market_symbol="BTCUSDT",
        timeframe="۱۵ دقیقه",
        leverage=2,
        idempotency_key="small-margin-paper-0001",
        now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
    )
    assert result["created"] is True
    assert Decimal(result["notional_usdt"]) >= Decimal("0.5")
    assert Decimal(result["notional_usdt"]) < Decimal("11")
    assert Decimal(result["margin_usdt"]) < Decimal("11")
    assert result["min_order_notional_usdt"] == "0.5"
    assert result["margin_min_notional_enforced"] is True
    assert result["margin_min_notional_status"] == "user_observed_ui_rule"


def test_confirmed_paper_entry_preserves_half_step_leverage(entry_db, monkeypatch):
    _mock_dependencies(monkeypatch)
    config = _config()
    create_paper_session(
        entry_db, user_id=911, initial_equity="1000", config=config
    )
    result = create_confirmed_paper_entry(
        entry_db,
        user_id=911,
        market_symbol="BTCUSDT",
        timeframe="۱۵ دقیقه",
        leverage="2.5",
        idempotency_key="paper-half-step-0001",
        now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
    )
    assert result["created"] is True
    assert Decimal(result["leverage"]) == Decimal("2.5")
    assert result["execution_authorized"] is False


def test_confirmed_paper_entry_blocks_tp_tranche_that_does_not_cover_actual_costs(entry_db, monkeypatch):
    _mock_dependencies(monkeypatch)
    import services.trading_bot_paper_entry as entry

    original = entry.analyze_bot_symbol

    def candidate_with_unprofitable_first_target(*args, **kwargs):
        result = original(*args, **kwargs)
        result["candidates"][0]["take_profit_levels"] = {
            "tp1": 101.1,
            "tp2": 110.0,
            "tp3": 115.0,
        }
        return result

    monkeypatch.setattr(entry, "analyze_bot_symbol", candidate_with_unprofitable_first_target)
    create_paper_session(
        entry_db, user_id=911, initial_equity="1000", config=_config()
    )

    with pytest.raises(PaperEntryError, match="paper_tp_ladder_net_reward_not_positive"):
        create_confirmed_paper_entry(
            entry_db,
            user_id=911,
            market_symbol="BTCUSDT",
            timeframe="۱۵ دقیقه",
            leverage=2,
            idempotency_key="tp-ladder-cost-block-0001",
        )

    assert entry_db.exec(
        select(TradingBotPaperPosition).where(
            TradingBotPaperPosition.user_id == 911,
            TradingBotPaperPosition.status == "open",
        )
    ).all() == []


def test_confirmed_entry_releases_lock_for_analysis_and_rejects_changed_equity(entry_db, monkeypatch):
    import services.trading_bot_paper_entry as entry
    from api.models import TradingBotPaperSession

    _mock_dependencies(monkeypatch)
    paper = create_paper_session(
        entry_db, user_id=911, initial_equity="1000", config=_config()
    )
    original_analyzer = entry.analyze_bot_symbol
    original_catalog = entry.fetch_public_margin_market_catalog
    original_orderbook = entry.fetch_nobitex_paper_orderbook

    def catalog_without_db_transaction(*args, **kwargs):
        assert not entry_db.in_transaction()
        return original_catalog(*args, **kwargs)

    def orderbook_without_db_transaction(*args, **kwargs):
        assert not entry_db.in_transaction()
        return original_orderbook(*args, **kwargs)

    monkeypatch.setattr(
        entry, "fetch_public_margin_market_catalog", catalog_without_db_transaction
    )
    monkeypatch.setattr(
        entry, "fetch_nobitex_paper_orderbook", orderbook_without_db_transaction
    )

    def mutate_equity_during_analysis(*args, **kwargs):
        assert not entry_db.in_transaction()
        result = original_analyzer(*args, **kwargs)
        row = entry_db.exec(
            select(TradingBotPaperSession).where(
                TradingBotPaperSession.id == paper.id
            )
        ).first()
        row.current_equity = "900"
        entry_db.add(row)
        entry_db.commit()
        return result

    monkeypatch.setattr(entry, "analyze_bot_symbol", mutate_equity_during_analysis)
    with pytest.raises(PaperEntryError, match="paper_entry_state_changed_retry"):
        create_confirmed_paper_entry(
            entry_db,
            user_id=911,
            market_symbol="BTCUSDT",
            timeframe="۱۵ دقیقه",
            leverage=2,
            idempotency_key="entry-state-revalidation-001",
            now=datetime(2026, 12, 12, 8, 0, tzinfo=timezone.utc),
        )

    assert entry_db.exec(
        select(TradingBotPaperPosition).where(
            TradingBotPaperPosition.user_id == 911,
            TradingBotPaperPosition.session_id == paper.id,
            TradingBotPaperPosition.status == "open",
        )
    ).all() == []
