from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, func
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, select

from api.models import TradingBotPaperEvent, TradingBotPaperFill, TradingBotPaperPosition, TradingBotPaperSession, User
from services.trading_bot_paper_engine import open_paper_position, update_paper_position
from services.trading_bot_paper_market_data import ClosedMarketCandle
from services.trading_bot_paper_persistence import (
    PaperPersistenceError,
    create_paper_session,
    load_user_paper_position,
    persist_paper_update,
)
from services.trading_bot_paper_worker import (
    process_open_paper_positions,
    process_nobitex_quote_exits,
)


@pytest.fixture
def paper_worker_db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(User(id=801, phone="09120000801", is_active=True))
        db.commit()
        yield db
    engine.dispose()


def _seed_open_position(db, *, quantity="1", side="long"):
    paper = create_paper_session(
        db, user_id=801, initial_equity="1000",
        config={"mode": "paper", "execution_authorized": False, "paper_execution_costs": {
            "fee_rate": "0.001",
            "exit_slippage_rate": "0.001",
            "renewal_fee_per_candle": "0",
            "cost_source": "user_estimate",
            "user_confirmed": True,
        }},
    )
    is_long = side == "long"
    position, entry_fill = open_paper_position(
        side=side, entry_price="100", quantity=quantity,
        stop_loss="90" if is_long else "110",
        take_profits=[("110", "0.5"), ("120", "0.5")] if is_long
        else [("90", "0.5"), ("80", "0.5")],
        fee_rate="0.001",
    )
    initial = update_paper_position(
        position, candle_high="101", candle_low="99", mark_price="100",
        fee_rate="0.001",
    )
    saved = persist_paper_update(
        db, user_id=801, session_id=paper.id, symbol="BTCUSDT",
        timeframe="5m", position=position, update=initial,
        entry_fill=entry_fill, event_key="seed-position",
        candle_timestamp=datetime(2026, 12, 11, 10, tzinfo=timezone.utc),
        cost_profile_snapshot={
            "version": 1,
            "fee_rate": "0.001",
            "exit_slippage_rate": "0.001",
            "captured_at": "2026-12-11T10:00:00+00:00",
            "source": "confirmed_session_settings",
        },
    )
    return paper, saved["position_id"]


def _candle(*, high="111", low="99", close="110"):
    opened = datetime(2026, 12, 11, 10, 5, tzinfo=timezone.utc)
    return ClosedMarketCandle(
        symbol="BTCUSDT", timeframe="۵ دقیقه", source="nobitex",
        opened_at=opened, closed_at=datetime(2026, 12, 11, 10, 10, tzinfo=timezone.utc),
        open="100", high=high, low=low, close=close, volume="10",
    )




def test_worker_rotates_sessions_after_cost_profile_block(paper_worker_db):
    """A blocked session must not monopolize the first slot of every cycle."""
    second_user = User(id=802, phone="09120000802", is_active=True)
    paper_worker_db.add(second_user)
    paper_worker_db.commit()
    first = create_paper_session(
        paper_worker_db, user_id=801, initial_equity="1000",
        config={}, started_at=datetime(2026, 12, 10, tzinfo=timezone.utc),
    )
    second = create_paper_session(
        paper_worker_db, user_id=802, initial_equity="1000",
        config={}, started_at=datetime(2026, 12, 10, 0, 1, tzinfo=timezone.utc),
    )
    first.updated_at = datetime(2026, 12, 10, tzinfo=timezone.utc)
    second.updated_at = datetime(2026, 12, 10, 0, 1, tzinfo=timezone.utc)
    paper_worker_db.add(first)
    paper_worker_db.add(second)
    paper_worker_db.commit()

    now = datetime(2026, 12, 11, 10, 11, tzinfo=timezone.utc)
    cycle_one = process_open_paper_positions(
        paper_worker_db, now=now, max_sessions=1,
    )
    paper_worker_db.refresh(first)
    paper_worker_db.refresh(second)
    assert cycle_one["blocked_cost_profile"] == 1
    assert first.updated_at == now
    assert second.updated_at < first.updated_at

    cycle_two = process_open_paper_positions(
        paper_worker_db, now=now + timedelta(minutes=1), max_sessions=1,
    )
    paper_worker_db.refresh(second)
    assert cycle_two["blocked_cost_profile"] == 1
    assert second.updated_at == now + timedelta(minutes=1)




def test_quote_worker_rotates_sessions_without_touching_database_every_cycle(
    paper_worker_db, monkeypatch,
):
    from services import trading_bot_paper_worker as worker

    second_user = User(id=802, phone="09120000802", is_active=True)
    paper_worker_db.add(second_user)
    paper_worker_db.commit()
    first = create_paper_session(
        paper_worker_db, user_id=801, initial_equity="1000", config={},
        started_at=datetime(2026, 12, 10, tzinfo=timezone.utc),
    )
    second = create_paper_session(
        paper_worker_db, user_id=802, initial_equity="1000", config={},
        started_at=datetime(2026, 12, 10, 0, 1, tzinfo=timezone.utc),
    )
    first.updated_at = datetime(2026, 12, 10, tzinfo=timezone.utc)
    second.updated_at = datetime(2026, 12, 10, 0, 1, tzinfo=timezone.utc)
    paper_worker_db.add(first)
    paper_worker_db.add(second)
    paper_worker_db.commit()

    monkeypatch.setattr(worker, "_quote_worker_session_cursor", 0)
    monkeypatch.setattr("core.nobitex_ws.set_nobitex_ws_symbols", lambda tickers: 0)
    visited = []
    monkeypatch.setattr(
        worker,
        "_record_worker_event",
        lambda db, **kwargs: visited.append(kwargs["session_id"]),
    )

    now = datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc)
    for offset in (0, 2, 4):
        stats = process_nobitex_quote_exits(
            paper_worker_db,
            now=now + timedelta(seconds=offset),
            max_sessions=1,
        )
        assert stats["sessions_seen"] == 1

    assert visited == [first.id, second.id, first.id]
    paper_worker_db.refresh(first)
    paper_worker_db.refresh(second)
    # Session recency is not mutated by the 2-second quote loop.
    assert first.updated_at == datetime(2026, 12, 10, tzinfo=timezone.utc)
    assert second.updated_at == datetime(2026, 12, 10, 0, 1, tzinfo=timezone.utc)


def test_quote_worker_keeps_symbols_for_sessions_outside_current_batch(paper_worker_db, monkeypatch):
    """Rotating the processed session batch must not unsubscribe other users' positions."""
    from services import trading_bot_paper_worker as worker

    first_session, _ = _seed_open_position(paper_worker_db)
    second_user = User(id=802, phone="09120000802", is_active=True)
    paper_worker_db.add(second_user)
    paper_worker_db.commit()
    second_session = create_paper_session(
        paper_worker_db,
        user_id=802,
        initial_equity="1000",
        config={"mode": "paper", "execution_authorized": False, "paper_execution_costs": {
            "fee_rate": "0.001",
            "exit_slippage_rate": "0.001",
            "renewal_fee_per_candle": "0",
            "cost_source": "user_estimate",
            "user_confirmed": True,
        }},
    )
    position, entry_fill = open_paper_position(
        side="long", entry_price="100", quantity="1", stop_loss="90",
        take_profits=[("110", "0.5"), ("120", "0.5")], fee_rate="0.001",
    )
    initial = update_paper_position(
        position, candle_high="101", candle_low="99", mark_price="100", fee_rate="0.001",
    )
    persist_paper_update(
        paper_worker_db, user_id=802, session_id=second_session.id, symbol="ETHUSDT",
        timeframe="5m", position=position, update=initial, entry_fill=entry_fill,
        event_key="seed-eth-position",
        candle_timestamp=datetime(2026, 12, 11, 10, tzinfo=timezone.utc),
        cost_profile_snapshot={
            "version": 1, "fee_rate": "0.001", "exit_slippage_rate": "0.001",
            "captured_at": "2026-12-11T10:00:00+00:00", "source": "confirmed_session_settings",
        },
    )

    monkeypatch.setattr(worker, "_quote_worker_session_cursor", 0)
    requested_symbols = []
    monkeypatch.setattr(
        "core.nobitex_ws.set_nobitex_ws_symbols",
        lambda symbols: requested_symbols.extend(symbols) or len(set(symbols)),
    )
    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_execution_snapshot",
        lambda *args, **kwargs: None,
    )

    stats = process_nobitex_quote_exits(
        paper_worker_db,
        now=datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc),
        max_sessions=1,
    )

    assert stats["sessions_seen"] == 1
    assert set(requested_symbols) == {"BTC-USD", "ETH-USD"}
    assert first_session.id != second_session.id


def test_worker_continues_to_later_positions_after_one_position_loader_fails(paper_worker_db):
    paper, first_position_id = _seed_open_position(paper_worker_db)
    eth_position, eth_entry_fill = open_paper_position(
        side="long", entry_price="100", quantity="1", stop_loss="90",
        take_profits=[("110", "0.5"), ("120", "0.5")], fee_rate="0.001",
    )
    eth_initial = update_paper_position(
        eth_position, candle_high="101", candle_low="99", mark_price="100",
        fee_rate="0.001",
    )
    second = persist_paper_update(
        paper_worker_db, user_id=801, session_id=paper.id, symbol="ETHUSDT",
        timeframe="5m", position=eth_position, update=eth_initial,
        entry_fill=eth_entry_fill, event_key="seed-eth-position",
        candle_timestamp=datetime(2026, 12, 11, 10, tzinfo=timezone.utc),
    )
    first_row = paper_worker_db.exec(
        select(TradingBotPaperPosition).where(TradingBotPaperPosition.id == first_position_id)
    ).one()
    first_row.updated_at = datetime(2026, 12, 11, 9, 59, tzinfo=timezone.utc)
    paper_worker_db.add(first_row)
    paper_worker_db.commit()

    def load_batch(symbol, timeframe, **kwargs):
        if symbol == "BTCUSDT":
            raise RuntimeError("temporary market-data failure")
        return [ClosedMarketCandle(
            symbol="ETHUSDT", timeframe="5m", source="nobitex",
            opened_at=datetime(2026, 12, 11, 10, 5, tzinfo=timezone.utc),
            closed_at=datetime(2026, 12, 11, 10, 10, tzinfo=timezone.utc),
            open="100", high="111", low="99", close="110", volume="10",
        )]

    stats = process_open_paper_positions(
        paper_worker_db, candles_loader=load_batch,
        now=datetime(2026, 12, 11, 10, 11, tzinfo=timezone.utc),
    )
    eth_row = paper_worker_db.exec(
        select(TradingBotPaperPosition).where(TradingBotPaperPosition.id == second["position_id"])
    ).one()
    assert stats["errors"] == 1
    assert stats["processed"] == 1
    assert eth_row.status == "open"
    assert Decimal(__import__("json").loads(eth_row.state_json)["remaining_quantity"]) == Decimal("0.5")


def test_worker_applies_closed_candle_to_open_paper_position(paper_worker_db):
    import json
    paper, position_id = _seed_open_position(paper_worker_db)
    # A later settings change must not rewrite this position's entry-time fee.
    config = json.loads(paper.config_json)
    config["paper_execution_costs"]["fee_rate"] = "0.02"
    config["paper_execution_costs"]["exit_slippage_rate"] = "0.02"
    paper.config_json = json.dumps(config)
    paper_worker_db.add(paper)
    paper_worker_db.commit()
    stats = process_open_paper_positions(
        paper_worker_db,
        candle_loader=lambda *args, **kwargs: _candle(),
        now=datetime(2026, 12, 11, 10, 11, tzinfo=timezone.utc),
    )
    row = paper_worker_db.exec(
        select(TradingBotPaperPosition).where(TradingBotPaperPosition.id == position_id)
    ).one()
    assert stats["processed"] == 1, stats
    assert row.status == "open"
    state = json.loads(row.state_json)
    assert Decimal(state["remaining_quantity"]) == Decimal("0.5")
    assert state["cost_profile_snapshot"]["fee_rate"] == "0.001"
    assert state["cost_profile_snapshot"]["exit_slippage_rate"] == "0.001"
    exit_fill = paper_worker_db.exec(
        select(TradingBotPaperFill).where(
            TradingBotPaperFill.position_id == position_id,
            TradingBotPaperFill.reason == "take_profit",
        )
    ).one()
    assert Decimal(exit_fill.fee) == Decimal("110") * Decimal("0.5") * Decimal("0.001")


def test_worker_keeps_managing_open_positions_when_auto_entry_is_disabled_and_kill_switch_is_active(paper_worker_db):
    import json

    paper, position_id = _seed_open_position(paper_worker_db)
    config = json.loads(paper.config_json)
    config["paper_auto_entry_enabled"] = False
    config["paper_kill_switch_active"] = True
    paper.config_json = json.dumps(config)
    paper_worker_db.add(paper)
    paper_worker_db.commit()

    stats = process_open_paper_positions(
        paper_worker_db,
        candle_loader=lambda *args, **kwargs: _candle(),
        now=datetime(2026, 12, 11, 10, 11, tzinfo=timezone.utc),
    )

    row = paper_worker_db.exec(
        select(TradingBotPaperPosition).where(TradingBotPaperPosition.id == position_id)
    ).one()
    state = json.loads(row.state_json)
    exit_fill = paper_worker_db.exec(
        select(TradingBotPaperFill).where(
            TradingBotPaperFill.position_id == position_id,
            TradingBotPaperFill.reason == "take_profit",
        )
    ).one()

    assert stats["processed"] == 1, stats
    assert row.status == "open"
    assert Decimal(state["remaining_quantity"]) == Decimal("0.5")
    assert Decimal(exit_fill.quantity) == Decimal("0.5")
    assert config["paper_auto_entry_enabled"] is False
    assert config["paper_kill_switch_active"] is True


def test_worker_requires_explicit_execution_cost_profile(paper_worker_db):
    paper, _ = _seed_open_position(paper_worker_db)
    paper.config_json = "{}"
    paper_worker_db.add(paper)
    paper_worker_db.commit()
    stats = process_open_paper_positions(
        paper_worker_db,
        candle_loader=lambda *args, **kwargs: pytest.fail("must not fetch candle without cost config"),
        now=datetime(2026, 12, 11, 10, 11, tzinfo=timezone.utc),
    )
    assert stats["blocked_cost_profile"] == 1
    assert stats["processed"] == 0


def test_worker_counts_no_new_closed_candle_without_persisting_routine_event(paper_worker_db):
    _seed_open_position(paper_worker_db)

    stats = process_open_paper_positions(
        paper_worker_db,
        candle_loader=lambda *args, **kwargs: None,
        now=datetime(2026, 12, 11, 10, 11, tzinfo=timezone.utc),
    )

    assert stats["skipped"] == 1
    assert stats["skip_no_new_closed_candles"] == 1
    events = paper_worker_db.exec(
        select(TradingBotPaperEvent).where(TradingBotPaperEvent.event_type == "worker_skip")
    ).all()
    assert events == []


def test_worker_duplicate_candle_does_not_duplicate_fills(paper_worker_db):
    paper, position_id = _seed_open_position(paper_worker_db)
    candle = _candle()
    loader = lambda *args, **kwargs: candle
    now = datetime(2026, 12, 11, 10, 11, tzinfo=timezone.utc)
    first = process_open_paper_positions(paper_worker_db, candle_loader=loader, now=now)
    before = paper_worker_db.exec(select(func.count()).select_from(TradingBotPaperFill)).one()
    second = process_open_paper_positions(paper_worker_db, candle_loader=loader, now=now)
    after = paper_worker_db.exec(select(func.count()).select_from(TradingBotPaperFill)).one()
    assert first["processed"] == 1
    assert second["duplicates"] == 1
    assert before == after


def test_worker_rejects_future_or_wrong_source_candle(paper_worker_db):
    paper, _ = _seed_open_position(paper_worker_db)
    bad = _candle()
    bad = ClosedMarketCandle(
        symbol=bad.symbol, timeframe=bad.timeframe, source="bitpin",
        opened_at=bad.opened_at, closed_at=bad.closed_at, open=bad.open,
        high=bad.high, low=bad.low, close=bad.close, volume=bad.volume,
    )
    stats = process_open_paper_positions(
        paper_worker_db, candle_loader=lambda *args, **kwargs: bad,
        now=datetime(2026, 12, 11, 10, 11, tzinfo=timezone.utc),
    )
    assert stats["skipped"] == 1
    assert stats["processed"] == 0
    assert paper_worker_db.exec(
        select(TradingBotPaperEvent).where(TradingBotPaperEvent.event_type == "worker_error")
    ).all() == []


def test_worker_rejects_nonzero_candle_based_renewal_fee(paper_worker_db):
    paper, _ = _seed_open_position(paper_worker_db)
    import json
    config = json.loads(paper.config_json)
    config["paper_execution_costs"]["renewal_fee_per_candle"] = "0.01"
    paper.config_json = json.dumps(config)
    paper_worker_db.add(paper)
    paper_worker_db.commit()
    stats = process_open_paper_positions(
        paper_worker_db,
        candle_loader=lambda *args, **kwargs: pytest.fail("must not fetch candle for unsupported renewal model"),
        now=datetime(2026, 12, 11, 10, 11, tzinfo=timezone.utc),
    )
    assert stats["blocked_cost_profile"] == 1
    assert stats["processed"] == 0


@pytest.mark.parametrize("bad_timestamp", ["naive_open", "naive_close", "wrong_interval"])
def test_worker_rejects_inconsistent_candle_timestamps(paper_worker_db, bad_timestamp):
    _seed_open_position(paper_worker_db)
    candle = _candle()
    opened, closed = candle.opened_at, candle.closed_at
    if bad_timestamp == "naive_open":
        opened = opened.replace(tzinfo=None)
    elif bad_timestamp == "naive_close":
        closed = closed.replace(tzinfo=None)
    else:
        closed = closed + timedelta(minutes=1)
    invalid = ClosedMarketCandle(
        symbol=candle.symbol, timeframe=candle.timeframe, source=candle.source,
        opened_at=opened, closed_at=closed, open=candle.open,
        high=candle.high, low=candle.low, close=candle.close, volume=candle.volume,
    )
    stats = process_open_paper_positions(
        paper_worker_db, candle_loader=lambda *args, **kwargs: invalid,
        now=datetime(2026, 12, 11, 10, 11, tzinfo=timezone.utc),
    )
    assert stats["skipped"] == 1
    assert stats["processed"] == 0
    assert paper_worker_db.exec(
        select(TradingBotPaperEvent).where(TradingBotPaperEvent.event_type == "worker_error")
    ).all() == []


def test_worker_requires_user_confirmed_cost_assumptions(paper_worker_db):
    paper, _ = _seed_open_position(paper_worker_db)
    import json
    config = json.loads(paper.config_json)
    config["paper_execution_costs"].pop("user_confirmed", None)
    paper.config_json = json.dumps(config)
    paper_worker_db.add(paper)
    paper_worker_db.commit()
    stats = process_open_paper_positions(
        paper_worker_db,
        candle_loader=lambda *args, **kwargs: pytest.fail("unconfirmed assumptions must block market reads"),
        now=datetime(2026, 12, 11, 10, 11, tzinfo=timezone.utc),
    )
    assert stats["blocked_cost_profile"] == 1
    assert stats["processed"] == 0

def test_worker_does_not_apply_entry_candle_to_new_position(paper_worker_db):
    paper, position_id = _seed_open_position(paper_worker_db)
    # The seeded position was opened at 10:00; this candle closes at 10:10.
    # Re-seed a position whose entry timestamp equals this candle's close.
    row = paper_worker_db.exec(
        select(TradingBotPaperPosition).where(TradingBotPaperPosition.id == position_id)
    ).one()
    row.opened_at = _candle().closed_at
    paper_worker_db.add(row)
    paper_worker_db.commit()

    stats = process_open_paper_positions(
        paper_worker_db,
        candle_loader=lambda *args, **kwargs: _candle(high="120", low="80", close="110"),
        now=datetime(2026, 12, 11, 10, 11, tzinfo=timezone.utc),
    )
    paper_worker_db.refresh(row)
    assert stats["skipped"] == 1
    assert stats["processed"] == 0
    assert row.status == "open"

def test_worker_accepts_cost_rates_at_configured_upper_bounds():
    from services.trading_bot_paper_worker import _cost_profile
    import json
    config = {
        "mode": "paper",
        "execution_authorized": False,
        "paper_execution_costs": {
            "fee_rate": "0.1",
            "exit_slippage_rate": "0.05",
            "renewal_fee_per_candle": "0",
            "cost_source": "user_estimate",
            "user_confirmed": True,
        },
    }
    fee, slippage, renewal = _cost_profile(json.dumps(config))
    assert fee == Decimal("0.1")
    assert slippage == Decimal("0.05")
    assert renewal == Decimal("0")


def test_worker_persists_safe_error_event_when_market_data_loader_fails(paper_worker_db):
    import json
    from api.models import TradingBotPaperEvent

    paper, position_id = _seed_open_position(paper_worker_db)

    def fail_loader(*args, **kwargs):
        raise RuntimeError("sensitive exception text must not be persisted")

    now = datetime(2026, 12, 12, 12, 34, tzinfo=timezone.utc)
    stats = process_open_paper_positions(
        paper_worker_db,
        candle_loader=fail_loader,
        now=now,
    )
    assert stats["errors"] == 1

    # Repeated failures for the same position are recorded once per 5-minute
    # bucket, not once per worker minute.
    process_open_paper_positions(
        paper_worker_db, candle_loader=fail_loader,
        now=now + timedelta(minutes=1),
    )
    process_open_paper_positions(
        paper_worker_db, candle_loader=fail_loader,
        now=now + timedelta(minutes=6),
    )
    events = paper_worker_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.user_id == paper.user_id,
            TradingBotPaperEvent.position_id == position_id,
            TradingBotPaperEvent.event_type == "worker_error",
        )
    ).all()
    assert len(events) == 2
    event = events[0]
    payload = json.loads(event.payload_json)
    assert payload["stage"] == "position_update"
    assert payload["error_code"] == "RuntimeError"
    assert payload["error_type"] == "RuntimeError"
    assert payload["provider"] == "nobitex"
    assert payload["position_id"] == position_id
    assert payload["correlation_id"].startswith(f"paper-position:{paper.id}:{position_id}:")
    assert payload["duration_ms"] >= 0
    assert "sensitive exception text" not in event.payload_json


def test_worker_persists_cost_profile_block_event(paper_worker_db):
    import json
    from api.models import TradingBotPaperEvent

    paper, _ = _seed_open_position(paper_worker_db)
    paper.config_json = "{}"
    paper_worker_db.add(paper)
    paper_worker_db.commit()
    now = datetime(2026, 12, 12, 12, 40, tzinfo=timezone.utc)
    stats = process_open_paper_positions(
        paper_worker_db,
        candle_loader=lambda *args, **kwargs: pytest.fail("blocked profile must not read market data"),
        now=now,
    )
    assert stats["blocked_cost_profile"] == 1
    event = paper_worker_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.user_id == paper.user_id,
            TradingBotPaperEvent.session_id == paper.id,
            TradingBotPaperEvent.event_type == "worker_blocked",
        )
    ).one()
    payload = json.loads(event.payload_json)
    assert payload["stage"] == "cost_profile"
    assert payload["error_code"] == "paper_execution_cost_profile_missing"


def test_worker_closes_position_at_30_day_expiry(paper_worker_db):
    from api.models import TradingBotPaperFill

    _, position_id = _seed_open_position(paper_worker_db)
    candle = _candle(high="102", low="99", close="101")
    row = paper_worker_db.exec(
        select(TradingBotPaperPosition).where(TradingBotPaperPosition.id == position_id)
    ).one()
    row.opened_at = candle.closed_at - timedelta(days=30)
    paper_worker_db.add(row)
    paper_worker_db.commit()

    stats = process_open_paper_positions(
        paper_worker_db,
        candle_loader=lambda *args, **kwargs: candle,
        now=datetime(2026, 12, 11, 10, 11, tzinfo=timezone.utc),
    )
    paper_worker_db.refresh(row)
    fills = paper_worker_db.exec(
        select(TradingBotPaperFill).where(
            TradingBotPaperFill.position_id == position_id
        ).order_by(TradingBotPaperFill.id)
    ).all()
    assert stats["processed"] == 1
    assert stats["expired_positions"] == 1
    assert row.status == "closed"
    assert fills[-1].reason == "expired"


def test_worker_does_not_expire_position_one_second_before_30_day_limit(paper_worker_db):
    _, position_id = _seed_open_position(paper_worker_db)
    candle = _candle(high="102", low="99", close="101")
    row = paper_worker_db.exec(
        select(TradingBotPaperPosition).where(TradingBotPaperPosition.id == position_id)
    ).one()
    row.opened_at = candle.closed_at - timedelta(days=30) + timedelta(seconds=1)
    paper_worker_db.add(row)
    paper_worker_db.commit()

    stats = process_open_paper_positions(
        paper_worker_db,
        candle_loader=lambda *args, **kwargs: candle,
        now=datetime(2026, 12, 11, 10, 11, tzinfo=timezone.utc),
    )
    paper_worker_db.refresh(row)
    assert stats["processed"] == 1
    assert stats["expired_positions"] == 0
    assert row.status == "open"


def test_worker_replays_missed_candles_in_order_and_applies_tp1_breakeven_stop(paper_worker_db):
    paper, position_id = _seed_open_position(paper_worker_db)
    first = _candle(high="111", low="99", close="110")
    second = ClosedMarketCandle(
        symbol="BTCUSDT", timeframe="5m", source="nobitex",
        opened_at=datetime(2026, 12, 11, 10, 10, tzinfo=timezone.utc),
        closed_at=datetime(2026, 12, 11, 10, 15, tzinfo=timezone.utc),
        open="110", high="112", low="99", close="100", volume="12",
    )
    stats = process_open_paper_positions(
        paper_worker_db,
        candles_loader=lambda *args, **kwargs: [first, second],
        now=datetime(2026, 12, 11, 10, 16, tzinfo=timezone.utc),
    )
    row = paper_worker_db.exec(
        select(TradingBotPaperPosition).where(TradingBotPaperPosition.id == position_id)
    ).one()
    fills = paper_worker_db.exec(
        select(TradingBotPaperFill).where(TradingBotPaperFill.position_id == position_id)
    ).all()
    assert stats["processed"] == 2, stats
    assert row.status == "closed"
    assert [fill.reason for fill in fills] == ["entry", "take_profit", "stop_loss"]


def test_worker_fails_closed_on_gap_in_catchup_batch(paper_worker_db):
    paper, position_id = _seed_open_position(paper_worker_db)
    first = _candle()
    third = ClosedMarketCandle(
        symbol="BTCUSDT", timeframe="5m", source="nobitex",
        opened_at=datetime(2026, 12, 11, 10, 15, tzinfo=timezone.utc),
        closed_at=datetime(2026, 12, 11, 10, 20, tzinfo=timezone.utc),
        open="107", high="111", low="106", close="110", volume="16",
    )
    stats = process_open_paper_positions(
        paper_worker_db,
        candles_loader=lambda *args, **kwargs: [first, third],
        now=datetime(2026, 12, 11, 10, 21, tzinfo=timezone.utc),
    )
    row = paper_worker_db.exec(
        select(TradingBotPaperPosition).where(TradingBotPaperPosition.id == position_id)
    ).one()
    assert stats["errors"] == 1
    assert stats["processed"] == 0
    assert row.status == "open"


def _quote_payload(*, bids, asks, trade_price, book_at, trade_at):
    return {
        "price": str(trade_price),
        "price_observed_at": trade_at.isoformat() if trade_at is not None else None,
        "price_timestamp_source": "exchange_trade_time",
        "book_observed_at": book_at.isoformat(),
        "best_bid": bids[0]["price"],
        "best_ask": asks[0]["price"],
        "bids": bids,
        "asks": asks,
    }


def test_quote_worker_applies_long_take_profit_and_keeps_candle_watermark_independent(
    paper_worker_db, monkeypatch,
):
    import json
    paper, position_id = _seed_open_position(paper_worker_db)
    session_row = paper_worker_db.get(TradingBotPaperSession, paper.id)
    session_config = json.loads(session_row.config_json)
    session_config["selected_account_mode"] = "main"
    session_row.config_json = json.dumps(session_config)
    paper_worker_db.add(session_row)
    paper_worker_db.commit()
    now = datetime(2026, 12, 18, 10, 0, 5, tzinfo=timezone.utc)
    book_at = now - timedelta(milliseconds=200)
    trade_at = now - timedelta(milliseconds=300)
    payload = _quote_payload(
        bids=[{"price": "111", "quantity": "0.5"}],
        asks=[{"price": "112", "quantity": "2"}],
        trade_price="111", book_at=book_at, trade_at=trade_at,
    )
    requested = []
    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_execution_snapshot",
        lambda ticker, **kwargs: (requested.append(ticker) or payload),
    )

    stats = process_nobitex_quote_exits(paper_worker_db, now=now)
    row = paper_worker_db.exec(
        select(TradingBotPaperPosition).where(TradingBotPaperPosition.id == position_id)
    ).one()
    state = json.loads(row.state_json)
    fills = paper_worker_db.exec(
        select(TradingBotPaperFill).where(
            TradingBotPaperFill.position_id == position_id,
            TradingBotPaperFill.reason == "take_profit",
        )
    ).all()
    assert requested == ["BTC-USD"]
    assert stats["fills"] == 1
    assert row.status == "open"
    assert Decimal(state["remaining_quantity"]) == Decimal("0.5")
    assert state["executed_take_profits"] == [0]
    assert state["last_quote_exit_at"] == book_at.isoformat()
    # The fixture already had a candle watermark; quote persistence must preserve it.
    assert state["last_candle_closed_at"] == "2026-12-11T10:00:00+00:00"
    assert len(fills) == 1
    assert Decimal(fills[0].price) == Decimal("111")

    # Replaying the same exchange book/trade timestamps cannot create a second fill.
    replay = process_nobitex_quote_exits(
        paper_worker_db, now=now + timedelta(seconds=1),
    )
    assert replay["duplicates"] == 1
    assert paper_worker_db.exec(
        select(func.count()).select_from(TradingBotPaperFill).where(
            TradingBotPaperFill.position_id == position_id,
        )
    ).one() == 2  # one entry fill plus one quote exit fill




def test_quote_worker_ignores_legacy_generic_minimum_without_margin_verification(
    paper_worker_db, monkeypatch,
):
    paper, position_id = _seed_open_position(paper_worker_db, quantity="0.001")
    import json
    row = paper_worker_db.exec(
        select(TradingBotPaperPosition).where(TradingBotPaperPosition.id == position_id)
    ).one()
    state = json.loads(row.state_json)
    state["cost_profile_snapshot"]["market_rules"] = {
        "min_notional_usdt": "11",
        "close_amount_step": "0.0000000001",
    }
    row.state_json = json.dumps(state)
    paper_worker_db.add(row)
    paper_worker_db.commit()

    now = datetime(2026, 12, 18, 10, 0, 5, tzinfo=timezone.utc)
    book_at = now - timedelta(milliseconds=200)
    trade_at = now - timedelta(milliseconds=300)
    payload = _quote_payload(
        bids=[{"price": "111", "quantity": "0.001"}],
        asks=[{"price": "112", "quantity": "0.001"}],
        trade_price="111", book_at=book_at, trade_at=trade_at,
    )
    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_execution_snapshot",
        lambda ticker, **kwargs: payload,
    )
    stats = process_nobitex_quote_exits(paper_worker_db, now=now)
    paper_worker_db.refresh(row)
    state = json.loads(row.state_json)
    assert stats["fills"] == 1
    assert row.status == "open"
    assert Decimal(state["remaining_quantity"]) == Decimal("0.0005")
    assert state["executed_take_profits"] == [0]



def test_quote_worker_enforces_observed_half_usdt_minimum_for_partial_tp(
    paper_worker_db, monkeypatch,
):
    paper, position_id = _seed_open_position(paper_worker_db, quantity="0.001")
    import json
    row = paper_worker_db.exec(
        select(TradingBotPaperPosition).where(TradingBotPaperPosition.id == position_id)
    ).one()
    state = json.loads(row.state_json)
    state["cost_profile_snapshot"]["market_rules"] = {
        "margin_min_notional_usdt": "0.5",
        "margin_min_notional_enforced": True,
        "margin_min_notional_status": "user_observed_ui_rule",
        "close_amount_step": "0.0000000001",
    }
    row.state_json = json.dumps(state)
    paper_worker_db.add(row)
    paper_worker_db.commit()

    now = datetime(2026, 12, 18, 10, 0, 5, tzinfo=timezone.utc)
    book_at = now - timedelta(milliseconds=200)
    trade_at = now - timedelta(milliseconds=300)
    payload = _quote_payload(
        bids=[{"price": "111", "quantity": "0.001"}],
        asks=[{"price": "112", "quantity": "0.001"}],
        trade_price="111", book_at=book_at, trade_at=trade_at,
    )
    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_execution_snapshot",
        lambda ticker, **kwargs: payload,
    )
    stats = process_nobitex_quote_exits(paper_worker_db, now=now)
    paper_worker_db.refresh(row)
    state = json.loads(row.state_json)
    assert stats["fills"] == 0
    assert stats["blocked_depth"] == 1
    assert row.status == "open"
    assert Decimal(state["remaining_quantity"]) == Decimal("0.001")
    assert state["executed_take_profits"] == []

def test_quote_worker_persists_partial_tp_depth_and_retries_only_the_residual(
    paper_worker_db, monkeypatch,
):
    import json
    _paper, position_id = _seed_open_position(paper_worker_db)
    now = datetime(2026, 12, 18, 10, 0, 5, tzinfo=timezone.utc)
    book_at = now - timedelta(milliseconds=200)
    trade_at = now - timedelta(milliseconds=300)
    payload = _quote_payload(
        bids=[{"price": "111", "quantity": "0.2"}],
        asks=[{"price": "112", "quantity": "2"}],
        trade_price="111", book_at=book_at, trade_at=trade_at,
    )
    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_execution_snapshot",
        lambda ticker, **kwargs: payload,
    )

    stats = process_nobitex_quote_exits(paper_worker_db, now=now)
    row = paper_worker_db.get(TradingBotPaperPosition, position_id)
    state = json.loads(row.state_json)
    assert stats["partial_take_profits"] == 1
    assert stats["fills"] == 1
    assert stats["blocked_depth"] == 0
    assert Decimal(state["remaining_quantity"]) == Decimal(".8")
    assert state["executed_take_profits"] == []
    assert state["take_profit_filled_quantities"] == ["0.2", "0"]

    later_now = now + timedelta(seconds=2)
    later_book = _quote_payload(
        bids=[{"price": "111", "quantity": "0.3"}],
        asks=[{"price": "112", "quantity": "2"}],
        trade_price="111",
        book_at=later_now - timedelta(milliseconds=200),
        trade_at=later_now - timedelta(milliseconds=300),
    )
    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_execution_snapshot",
        lambda ticker, **kwargs: later_book,
    )
    second = process_nobitex_quote_exits(paper_worker_db, now=later_now)
    row = paper_worker_db.get(TradingBotPaperPosition, position_id)
    state = json.loads(row.state_json)
    assert second["fills"] == 1
    assert state["executed_take_profits"] == [0]
    assert state["take_profit_filled_quantities"] == ["0.5", "0"]
    assert Decimal(state["remaining_quantity"]) == Decimal(".5")
    assert state["breakeven_activated"] is True


def test_quote_worker_retries_partial_stop_after_rebound_and_persists_latch(
    paper_worker_db, monkeypatch,
):
    paper, position_id = _seed_open_position(paper_worker_db)
    first_now = datetime(2026, 12, 18, 10, 0, 5, tzinfo=timezone.utc)
    first_book_at = first_now - timedelta(milliseconds=200)
    first_trade_at = first_now - timedelta(milliseconds=300)
    second_now = first_now + timedelta(seconds=2)
    second_book_at = second_now - timedelta(milliseconds=200)
    second_trade_at = second_now - timedelta(milliseconds=300)
    snapshots = [
        _quote_payload(
            bids=[{"price": "89", "quantity": "0.4"}],
            asks=[{"price": "90", "quantity": "2"}],
            trade_price="89", book_at=first_book_at, trade_at=first_trade_at,
        ),
        _quote_payload(
            bids=[{"price": "99", "quantity": "0.2"}],
            asks=[{"price": "100", "quantity": "2"}],
            trade_price="99", book_at=second_book_at, trade_at=second_trade_at,
        ),
    ]
    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_execution_snapshot",
        lambda ticker, **kwargs: snapshots.pop(0),
    )

    first = process_nobitex_quote_exits(paper_worker_db, now=first_now)
    row = paper_worker_db.exec(
        select(TradingBotPaperPosition).where(TradingBotPaperPosition.id == position_id)
    ).one()
    import json
    state = json.loads(row.state_json)
    assert first["partial_stops"] == 1
    assert Decimal(state["remaining_quantity"]) == Decimal("0.6")
    assert state["stop_triggered"] is True

    # Restart the DB session between partial stop fills to prove the
    # remaining quantity and stop latch are restored from persisted state.
    bind = paper_worker_db.get_bind()
    paper_worker_db.close()
    with Session(bind) as restarted_db:
        second = process_nobitex_quote_exits(restarted_db, now=second_now)
        restarted_row = restarted_db.exec(
            select(TradingBotPaperPosition).where(
                TradingBotPaperPosition.id == position_id
            )
        ).one()
        state = json.loads(restarted_row.state_json)
        assert second["partial_stops"] == 1
        assert Decimal(state["remaining_quantity"]) == Decimal("0.4")
        assert state["stop_triggered"] is True
        stop_fills = restarted_db.exec(
            select(TradingBotPaperFill).where(
                TradingBotPaperFill.position_id == position_id,
                TradingBotPaperFill.reason == "stop_loss",
            )
        ).all()
        assert [Decimal(fill.quantity) for fill in stop_fills] == [
            Decimal("0.4"), Decimal("0.2")
        ]


def test_quote_worker_does_not_process_stale_or_missing_ws_snapshots(
    paper_worker_db, monkeypatch,
):
    _seed_open_position(paper_worker_db)
    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_execution_snapshot",
        lambda ticker, **kwargs: None,
    )
    stats = process_nobitex_quote_exits(
        paper_worker_db, now=datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc),
    )
    assert stats["stale_quotes"] == 1
    assert stats["fills"] == 0


def test_quote_worker_fails_closed_and_audits_simultaneous_stop_and_target(
    paper_worker_db, monkeypatch,
):
    _seed_open_position(paper_worker_db)
    now = datetime(2026, 12, 18, 10, 0, 5, tzinfo=timezone.utc)
    book_at = now - timedelta(milliseconds=200)
    trade_at = now - timedelta(milliseconds=300)
    payload = _quote_payload(
        bids=[{"price": "111", "quantity": "2"}],
        asks=[{"price": "112", "quantity": "2"}],
        trade_price="89", book_at=book_at, trade_at=trade_at,
    )
    later_now = now + timedelta(seconds=2)
    later_payload = _quote_payload(
        bids=[{"price": "111", "quantity": "2"}],
        asks=[{"price": "112", "quantity": "2"}],
        trade_price="89",
        book_at=book_at + timedelta(seconds=2),
        trade_at=trade_at + timedelta(seconds=2),
    )
    snapshots = [payload, later_payload]
    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_execution_snapshot",
        lambda ticker, **kwargs: snapshots.pop(0),
    )
    stats = process_nobitex_quote_exits(paper_worker_db, now=now)
    later_stats = process_nobitex_quote_exits(paper_worker_db, now=later_now)
    assert stats["ambiguous"] == 1
    assert later_stats["ambiguous"] == 1
    assert stats["fills"] == 0
    events = paper_worker_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.event_type == "quote_exit_ambiguous",
        )
    ).all()
    assert len(events) == 1



def test_quote_worker_latches_stop_when_initial_orderbook_has_no_valid_fill(
    paper_worker_db, monkeypatch,
):
    _, position_id = _seed_open_position(paper_worker_db)
    first_now = datetime(2026, 12, 18, 10, 0, 5, tzinfo=timezone.utc)
    second_now = first_now + timedelta(seconds=2)
    snapshots = [
        _quote_payload(
            bids=[{"price": "89", "quantity": "0.00000000001"}],
            asks=[{"price": "90", "quantity": "2"}],
            trade_price="89",
            book_at=first_now - timedelta(milliseconds=200),
            trade_at=first_now - timedelta(milliseconds=300),
        ),
        _quote_payload(
            bids=[{"price": "99", "quantity": "2"}],
            asks=[{"price": "100", "quantity": "2"}],
            trade_price="99",
            book_at=second_now - timedelta(milliseconds=200),
            trade_at=second_now - timedelta(milliseconds=300),
        ),
    ]
    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_execution_snapshot",
        lambda ticker, **kwargs: snapshots.pop(0),
    )

    first = process_nobitex_quote_exits(paper_worker_db, now=first_now)
    row = paper_worker_db.exec(
        select(TradingBotPaperPosition).where(TradingBotPaperPosition.id == position_id)
    ).one()
    import json
    state = json.loads(row.state_json)
    assert first["stop_latches"] == 1
    assert row.status == "open"
    assert state["stop_triggered"] is True
    assert Decimal(state["remaining_quantity"]) == Decimal("1")

    # Simulate a Scheduler process/session restart between the stop latch
    # and the next executable quote. The latch must survive only in the DB.
    bind = paper_worker_db.get_bind()
    paper_worker_db.close()
    with Session(bind) as restarted_db:
        second = process_nobitex_quote_exits(restarted_db, now=second_now)
        restarted_row = restarted_db.exec(
            select(TradingBotPaperPosition).where(
                TradingBotPaperPosition.id == position_id
            )
        ).one()
        state = json.loads(restarted_row.state_json)
        assert second["closed_positions"] == 1
        assert restarted_row.status == "closed"
        assert state["stop_triggered"] is False
        assert Decimal(state["remaining_quantity"]) == Decimal("0")


def test_quote_worker_latches_stop_when_partial_fill_is_below_margin_minimum(
    paper_worker_db, monkeypatch,
):
    _, position_id = _seed_open_position(paper_worker_db, quantity="0.001")
    row = paper_worker_db.exec(
        select(TradingBotPaperPosition).where(TradingBotPaperPosition.id == position_id)
    ).one()
    import json
    state = json.loads(row.state_json)
    state["cost_profile_snapshot"]["market_rules"] = {
        "margin_min_notional_usdt": "0.5",
        "margin_min_notional_enforced": True,
        "close_amount_step": "0.0000000001",
    }
    row.state_json = json.dumps(state)
    paper_worker_db.add(row)
    paper_worker_db.commit()

    now = datetime(2026, 12, 18, 10, 0, 5, tzinfo=timezone.utc)
    payload = _quote_payload(
        bids=[{"price": "89", "quantity": "0.0001"}],
        asks=[{"price": "90", "quantity": "2"}],
        trade_price="89",
        book_at=now - timedelta(milliseconds=200),
        trade_at=now - timedelta(milliseconds=300),
    )
    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_execution_snapshot",
        lambda ticker, **kwargs: payload,
    )

    stats = process_nobitex_quote_exits(paper_worker_db, now=now)
    paper_worker_db.refresh(row)
    state = json.loads(row.state_json)
    assert stats["blocked_depth"] == 1
    assert stats["stop_latches"] == 1
    assert row.status == "open"
    assert state["stop_triggered"] is True
    assert Decimal(state["remaining_quantity"]) == Decimal("0.001")


def test_quote_worker_executes_take_profit_with_fresh_book_and_stale_trade(
    paper_worker_db, monkeypatch,
):
    import json
    _, position_id = _seed_open_position(paper_worker_db)
    now = datetime(2026, 12, 19, 10, 0, 5, tzinfo=timezone.utc)
    payload = _quote_payload(
        bids=[{"price": "111", "quantity": "2"}],
        asks=[{"price": "112", "quantity": "2"}],
        trade_price="100",
        book_at=now - timedelta(milliseconds=200),
        trade_at=now - timedelta(seconds=30),
    )
    payload["trade_is_fresh"] = False
    payload["trade_stale_reason"] = "trade_too_old"
    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_execution_snapshot",
        lambda ticker, **kwargs: payload,
    )

    stats = process_nobitex_quote_exits(paper_worker_db, now=now)
    row = paper_worker_db.get(TradingBotPaperPosition, position_id)
    state = json.loads(row.state_json)
    fills = paper_worker_db.exec(
        select(TradingBotPaperFill).where(
            TradingBotPaperFill.position_id == position_id,
            TradingBotPaperFill.reason == "take_profit",
        )
    ).all()

    assert stats["stale_quotes"] == 0
    assert stats["stale_trades"] == 1
    assert stats["fills"] == 1
    assert len(fills) == 1
    assert row.status == "open"
    assert Decimal(state["remaining_quantity"]) == Decimal("0.5")


def test_quote_worker_does_not_trigger_stop_loss_from_stale_trade(
    paper_worker_db, monkeypatch,
):
    import json
    _, position_id = _seed_open_position(paper_worker_db)
    now = datetime(2026, 12, 19, 10, 0, 5, tzinfo=timezone.utc)
    payload = _quote_payload(
        bids=[{"price": "99", "quantity": "2"}],
        asks=[{"price": "100", "quantity": "2"}],
        trade_price="89",
        book_at=now - timedelta(milliseconds=200),
        trade_at=now - timedelta(seconds=30),
    )
    payload["trade_is_fresh"] = False
    payload["trade_stale_reason"] = "trade_too_old"
    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_execution_snapshot",
        lambda ticker, **kwargs: payload,
    )

    stats = process_nobitex_quote_exits(paper_worker_db, now=now)
    row = paper_worker_db.get(TradingBotPaperPosition, position_id)
    state = json.loads(row.state_json)
    assert stats["stale_trades"] == 1
    assert stats["fills"] == 0
    assert row.status == "open"
    assert state.get("stop_triggered") is not True


def test_quote_worker_executes_take_profit_when_trade_timestamp_is_missing(
    paper_worker_db, monkeypatch,
):
    import json
    _, position_id = _seed_open_position(paper_worker_db)
    now = datetime(2026, 12, 21, 10, 0, 5, tzinfo=timezone.utc)
    payload = _quote_payload(
        bids=[{"price": "111", "quantity": "2"}],
        asks=[{"price": "112", "quantity": "2"}],
        trade_price="100",
        book_at=now - timedelta(milliseconds=200),
        trade_at=None,
    )
    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_execution_snapshot",
        lambda ticker, **kwargs: payload,
    )

    stats = process_nobitex_quote_exits(paper_worker_db, now=now)
    row = paper_worker_db.get(TradingBotPaperPosition, position_id)
    state = json.loads(row.state_json)
    fills = paper_worker_db.exec(
        select(TradingBotPaperFill).where(
            TradingBotPaperFill.position_id == position_id,
            TradingBotPaperFill.reason == "take_profit",
        )
    ).all()
    errors = paper_worker_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.position_id == position_id,
            TradingBotPaperEvent.event_type == "worker_error",
        )
    ).all()

    assert stats["stale_trades"] == 1
    assert stats["errors"] == 0
    assert stats["fills"] == 1
    assert len(fills) == 1
    assert not errors
    assert row.status == "open"
    assert Decimal(state["remaining_quantity"]) == Decimal("0.5")


def test_quote_worker_triggers_stop_loss_from_fresh_book_when_trade_timestamp_is_missing(
    paper_worker_db, monkeypatch,
):
    import json
    _, position_id = _seed_open_position(paper_worker_db)
    now = datetime(2026, 12, 21, 10, 0, 5, tzinfo=timezone.utc)
    payload = _quote_payload(
        bids=[{"price": "89", "quantity": "2"}],
        asks=[{"price": "90", "quantity": "2"}],
        trade_price="89",
        book_at=now - timedelta(milliseconds=200),
        trade_at=None,
    )
    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_execution_snapshot",
        lambda ticker, **kwargs: payload,
    )

    stats = process_nobitex_quote_exits(paper_worker_db, now=now)
    row = paper_worker_db.get(TradingBotPaperPosition, position_id)
    state = json.loads(row.state_json)
    errors = paper_worker_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.position_id == position_id,
            TradingBotPaperEvent.event_type == "worker_error",
        )
    ).all()
    stop_fills = paper_worker_db.exec(
        select(TradingBotPaperFill).where(
            TradingBotPaperFill.position_id == position_id,
            TradingBotPaperFill.reason == "stop_loss",
        )
    ).all()

    assert stats["stale_trades"] == 1
    assert stats["errors"] == 0
    assert stats["fills"] == 1
    assert len(stop_fills) == 1
    assert not errors
    assert row.status == "closed"
    assert state.get("closed") is True




def test_quote_worker_does_not_rewrite_an_already_latched_stop_on_every_quote(
    paper_worker_db, monkeypatch,
):
    _seed_open_position(paper_worker_db)
    first_now = datetime(2026, 12, 18, 10, 0, 5, tzinfo=timezone.utc)
    second_now = first_now + timedelta(seconds=2)
    snapshots = [
        _quote_payload(
            bids=[{"price": "89", "quantity": "0.00000000001"}],
            asks=[{"price": "90", "quantity": "2"}],
            trade_price="89",
            book_at=first_now - timedelta(milliseconds=200),
            trade_at=first_now - timedelta(milliseconds=300),
        ),
        _quote_payload(
            bids=[{"price": "89", "quantity": "0.00000000001"}],
            asks=[{"price": "90", "quantity": "2"}],
            trade_price="89",
            book_at=second_now - timedelta(milliseconds=200),
            trade_at=second_now - timedelta(milliseconds=300),
        ),
    ]
    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_execution_snapshot",
        lambda ticker, **kwargs: snapshots.pop(0),
    )

    first = process_nobitex_quote_exits(paper_worker_db, now=first_now)
    second = process_nobitex_quote_exits(paper_worker_db, now=second_now)

    assert first["stop_latches"] == 1
    assert second["stop_latches"] == 0
    blocked_events = paper_worker_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.event_type == "quote_exit_blocked",
        )
    ).all()
    assert len(blocked_events) == 1



def test_worker_error_audit_event_returns_false_when_repeated_within_five_minutes(paper_worker_db):
    from services.trading_bot_paper_worker import _record_worker_event

    paper, position_id = _seed_open_position(paper_worker_db)
    now = datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc)
    first = _record_worker_event(
        paper_worker_db,
        user_id=paper.user_id,
        session_id=paper.id,
        position_id=position_id,
        event_type="worker_error",
        event_key="worker-error-first",
        payload={"error_type": "RuntimeError"},
        occurred_at=now,
    )
    second = _record_worker_event(
        paper_worker_db,
        user_id=paper.user_id,
        session_id=paper.id,
        position_id=position_id,
        event_type="worker_error",
        event_key="worker-error-second",
        payload={"error_type": "RuntimeError"},
        occurred_at=now + timedelta(seconds=2),
    )

    assert first is True
    assert second is False
    events = paper_worker_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.event_type == "worker_error",
            TradingBotPaperEvent.position_id == position_id,
        )
    ).all()
    assert len(events) == 1


def test_quote_worker_triggers_and_retries_partial_stop_from_fresh_book_with_stale_trade(
    paper_worker_db, monkeypatch,
):
    import json
    _, position_id = _seed_open_position(paper_worker_db)
    first_now = datetime(2026, 12, 21, 11, 0, 5, tzinfo=timezone.utc)
    second_now = first_now + timedelta(seconds=2)
    snapshots = [
        _quote_payload(
            bids=[{"price": "89", "quantity": "0.4"}],
            asks=[{"price": "90", "quantity": "2"}],
            trade_price="100",
            book_at=first_now - timedelta(milliseconds=200),
            trade_at=first_now - timedelta(seconds=30),
        ),
        _quote_payload(
            bids=[{"price": "89", "quantity": "0.6"}],
            asks=[{"price": "90", "quantity": "2"}],
            trade_price="100",
            book_at=second_now - timedelta(milliseconds=200),
            trade_at=second_now - timedelta(seconds=30),
        ),
    ]
    for payload in snapshots:
        payload["trade_is_fresh"] = False
        payload["trade_stale_reason"] = "trade_too_old"
    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_execution_snapshot",
        lambda ticker, **kwargs: snapshots.pop(0),
    )

    first = process_nobitex_quote_exits(paper_worker_db, now=first_now)
    row = paper_worker_db.get(TradingBotPaperPosition, position_id)
    state = json.loads(row.state_json)
    assert first["stale_trades"] == 1
    assert first["fills"] == 1
    assert row.status == "open"
    assert state["stop_triggered"] is True
    assert Decimal(state["remaining_quantity"]) == Decimal("0.6")

    second = process_nobitex_quote_exits(paper_worker_db, now=second_now)
    paper_worker_db.refresh(row)
    state = json.loads(row.state_json)
    stop_fills = paper_worker_db.exec(
        select(TradingBotPaperFill).where(
            TradingBotPaperFill.position_id == position_id,
            TradingBotPaperFill.reason == "stop_loss",
        )
    ).all()
    errors = paper_worker_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.position_id == position_id,
            TradingBotPaperEvent.event_type == "worker_error",
        )
    ).all()

    assert second["stale_trades"] == 1
    assert second["fills"] == 1
    assert second["closed_positions"] == 1
    assert [Decimal(fill.quantity) for fill in stop_fills] == [
        Decimal("0.4"), Decimal("0.6")
    ]
    assert row.status == "closed"
    assert Decimal(state["remaining_quantity"]) == Decimal("0")
    assert not errors



def test_quote_worker_triggers_and_retries_short_partial_stop_from_fresh_book_with_stale_trade(
    paper_worker_db, monkeypatch,
):
    import json
    _, position_id = _seed_open_position(paper_worker_db, side="short")
    first_now = datetime(2026, 12, 21, 12, 0, 5, tzinfo=timezone.utc)
    second_now = first_now + timedelta(seconds=2)
    snapshots = [
        _quote_payload(
            bids=[{"price": "109", "quantity": "2"}],
            asks=[{"price": "110", "quantity": "0.4"}],
            trade_price="100",
            book_at=first_now - timedelta(milliseconds=200),
            trade_at=first_now - timedelta(seconds=30),
        ),
        _quote_payload(
            bids=[{"price": "109", "quantity": "2"}],
            asks=[{"price": "110", "quantity": "0.6"}],
            trade_price="100",
            book_at=second_now - timedelta(milliseconds=200),
            trade_at=second_now - timedelta(seconds=30),
        ),
    ]
    for payload in snapshots:
        payload["trade_is_fresh"] = False
        payload["trade_stale_reason"] = "trade_too_old"
    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_execution_snapshot",
        lambda ticker, **kwargs: snapshots.pop(0),
    )

    first = process_nobitex_quote_exits(paper_worker_db, now=first_now)
    row = paper_worker_db.get(TradingBotPaperPosition, position_id)
    state = json.loads(row.state_json)
    assert first["stale_trades"] == 1
    assert first["fills"] == 1
    assert row.status == "open"
    assert state["stop_triggered"] is True
    assert Decimal(state["remaining_quantity"]) == Decimal("0.6")

    second = process_nobitex_quote_exits(paper_worker_db, now=second_now)
    paper_worker_db.refresh(row)
    state = json.loads(row.state_json)
    stop_fills = paper_worker_db.exec(
        select(TradingBotPaperFill).where(
            TradingBotPaperFill.position_id == position_id,
            TradingBotPaperFill.reason == "stop_loss",
        )
    ).all()
    errors = paper_worker_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.position_id == position_id,
            TradingBotPaperEvent.event_type == "worker_error",
        )
    ).all()

    assert second["stale_trades"] == 1
    assert second["fills"] == 1
    assert second["closed_positions"] == 1
    assert [Decimal(fill.quantity) for fill in stop_fills] == [
        Decimal("0.4"), Decimal("0.6")
    ]
    assert row.status == "closed"
    assert Decimal(state["remaining_quantity"]) == Decimal("0")
    assert not errors



def test_quote_worker_logs_blocked_stop_without_trade_price(
    paper_worker_db, monkeypatch,
):
    import json

    _, position_id = _seed_open_position(paper_worker_db)
    now = datetime(2026, 12, 21, 10, 0, 5, tzinfo=timezone.utc)
    payload = _quote_payload(
        bids=[{"price": "89", "quantity": "0.00000000001"}],
        asks=[{"price": "90", "quantity": "2"}],
        trade_price=None,
        book_at=now - timedelta(milliseconds=200),
        trade_at=None,
    )
    payload.pop("price", None)
    monkeypatch.setattr(
        "core.nobitex_ws.get_nobitex_execution_snapshot",
        lambda ticker, **kwargs: payload,
    )

    stats = process_nobitex_quote_exits(paper_worker_db, now=now)
    row = paper_worker_db.get(TradingBotPaperPosition, position_id)
    state = json.loads(row.state_json)
    blocked_events = paper_worker_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.position_id == position_id,
            TradingBotPaperEvent.event_type == "quote_exit_blocked",
        )
    ).all()
    worker_errors = paper_worker_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.position_id == position_id,
            TradingBotPaperEvent.event_type == "worker_error",
        )
    ).all()

    assert stats["stale_trades"] == 1
    assert stats["blocked_depth"] == 1
    assert stats["stop_latches"] == 1
    assert stats["errors"] == 0
    assert row.status == "open"
    assert state["stop_triggered"] is True
    assert len(blocked_events) == 1
    blocked_payload = json.loads(blocked_events[0].payload_json)
    assert blocked_payload["reason"] == "stop_triggered_but_no_executable_depth"
    assert "last_trade_price" not in blocked_payload
    assert not worker_errors


def test_quote_exit_cannot_overwrite_position_changed_by_concurrent_close(paper_worker_db):
    paper, position_id = _seed_open_position(paper_worker_db)
    row = paper_worker_db.get(TradingBotPaperPosition, position_id)
    stale_updated_at = row.updated_at
    position = load_user_paper_position(
        paper_worker_db,
        user_id=paper.user_id,
        session_id=paper.id,
        position_id=position_id,
    )
    stale_quote_update = update_paper_position(
        position,
        candle_high="101",
        candle_low="99",
        mark_price="100",
        fee_rate="0.001",
    )

    # Simulate a manual-close transaction winning while the quote worker is
    # waiting on market data. Its newer timestamp must invalidate the quote.
    row.updated_at = stale_updated_at + timedelta(seconds=1)
    paper_worker_db.add(row)
    paper_worker_db.commit()

    with pytest.raises(PaperPersistenceError, match="paper_position_changed_during_update"):
        persist_paper_update(
            paper_worker_db,
            user_id=paper.user_id,
            session_id=paper.id,
            symbol=row.symbol,
            timeframe=row.timeframe,
            position=position,
            update=stale_quote_update,
            event_key=f"quote-exit-race:{paper.id}:{position_id}",
            candle_timestamp=datetime.now(timezone.utc),
            position_id=position_id,
            expected_updated_at=stale_updated_at,
            update_source="quote",
        )

    paper_worker_db.refresh(row)
    assert row.updated_at == stale_updated_at + timedelta(seconds=1)
    assert row.status == "open"


def test_bnb_is_in_static_nobitex_channels_for_api_live_position_prices():
    """The API process needs its own BNB subscriptions; scheduler dynamics are process-local."""
    from core.nobitex_ws import (
        SUBSCRIBE_ORDERBOOK_CHANNELS,
        SUBSCRIBE_STATS_CHANNELS,
        SUBSCRIBE_TRADES_CHANNELS,
    )

    assert "public:orderbook-BNBUSDT" in SUBSCRIBE_ORDERBOOK_CHANNELS
    assert "public:trades-BNBUSDT" in SUBSCRIBE_TRADES_CHANNELS
    assert "public:market-stats-BNBUSDT" in SUBSCRIBE_STATS_CHANNELS

def test_quote_worker_refreshes_stale_books_through_rest_when_using_runtime_clock(
    paper_worker_db, monkeypatch,
):
    from core import nobitex_ws

    _seed_open_position(paper_worker_db)
    now = datetime.now(timezone.utc)
    payload = _quote_payload(
        bids=[{"price": "99.9", "quantity": "2"}],
        asks=[{"price": "100.1", "quantity": "2"}],
        trade_price="100",
        book_at=now - timedelta(milliseconds=200),
        trade_at=now - timedelta(milliseconds=300),
    )
    refresh_calls = []
    monkeypatch.setattr(
        nobitex_ws,
        "refresh_nobitex_orderbooks_rest",
        lambda: refresh_calls.append(True)
        or {"status": "ok", "requested": 1, "updated": 1},
    )
    monkeypatch.setattr(
        nobitex_ws, "get_nobitex_execution_snapshot", lambda *_args, **_kwargs: payload
    )

    stats = process_nobitex_quote_exits(paper_worker_db)

    assert refresh_calls == [True]
    assert stats["rest_orderbook_refresh_updated"] == 1
    assert stats["stale_quotes"] == 0
    assert stats["fills"] == 0

