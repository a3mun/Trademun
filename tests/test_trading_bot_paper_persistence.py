import json
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, func
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, select

from api.models import TradingBotPaperEvent, TradingBotPaperFill, TradingBotPaperPosition, User
from services.trading_bot_paper_engine import open_paper_position, update_paper_position
from services.trading_bot_paper_persistence import (
    PaperPersistenceError,
    create_paper_session,
    count_user_paper_positions,
    list_user_paper_positions,
    load_user_paper_position,
    persist_paper_update,
    stop_paper_session,
)


@pytest.fixture
def paper_db():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(User(id=101, phone="09120000101", is_active=True))
        db.add(User(id=202, phone="09120000202", is_active=True))
        db.commit()
        yield db
    engine.dispose()


def make_update():
    position, entry_fill = open_paper_position(
        side="long", entry_price="100", quantity="1", stop_loss="95",
        take_profits=[("105", ".5"), ("110", ".3"), ("115", ".2")],
        fee_rate=".001", margin_usdt="25", leverage=3,
        risk_profile="conservative",
    )
    update = update_paper_position(
        position, candle_high="106", candle_low="99", mark_price="104",
        fee_rate=".001",
    )
    return position, entry_fill, update


def test_paper_session_and_position_are_persisted_for_owner_only(paper_db):
    paper_session = create_paper_session(
        paper_db, user_id=101, initial_equity="1000.00",
        config={"risk_profile": "conservative"},
    )
    original, entry_fill, update = make_update()
    result = persist_paper_update(
        paper_db, user_id=101, session_id=paper_session.id,
        symbol="btcusdt", position=original, entry_fill=entry_fill,
        update=update, event_key="BTCUSDT:5m:2026-12-11T10:00:00Z",
        candle_timestamp=datetime(2026, 12, 11, 10, tzinfo=timezone.utc),
    )
    assert result["processed"] is True
    rows = list_user_paper_positions(paper_db, user_id=101, session_id=paper_session.id)
    assert len(rows) == 1
    assert rows[0].symbol == "BTCUSDT"
    assert rows[0].status == "open"
    restored = load_user_paper_position(
        paper_db,
        user_id=101,
        session_id=paper_session.id,
        position_id=result["position_id"],
    )
    assert restored.move_stop_to_breakeven_after_tp1 is True
    assert restored.breakeven_activated is True
    assert restored.stop_loss >= restored.entry_price
    assert list_user_paper_positions(
        paper_db, user_id=202, session_id=paper_session.id
    ) == []
    fills = paper_db.exec(select(TradingBotPaperFill)).all()
    assert [fill.reason for fill in fills] == ["entry", "take_profit"]
    event = paper_db.get(TradingBotPaperEvent, result["event_id"])
    event_payload = json.loads(event.payload_json)
    assert event_payload["breakeven_activated"] is True
    assert event_payload["move_stop_to_breakeven_after_tp1"] is True
    assert Decimal(event_payload["stop_loss"]) >= Decimal("100")


def test_ambiguous_intrabar_event_keeps_position_open_and_records_uncertainty(paper_db):
    paper_session = create_paper_session(paper_db, user_id=101, initial_equity="1000")
    original, entry_fill = open_paper_position(
        side="long", entry_price="100", quantity="1", stop_loss="95",
        take_profits=[("105", ".5"), ("110", ".3"), ("115", ".2")],
        fee_rate=".001",
    )
    initial_update = update_paper_position(
        original, candle_high="101", candle_low="99", mark_price="100",
        fee_rate=".001",
    )
    created = persist_paper_update(
        paper_db, user_id=101, session_id=paper_session.id, symbol="BTCUSDT",
        position=original, entry_fill=entry_fill, update=initial_update,
        event_key="ambiguous-intrabar-entry",
        candle_timestamp=datetime(2026, 12, 11, 10, tzinfo=timezone.utc),
    )

    row = paper_db.get(TradingBotPaperPosition, created["position_id"])
    restored = load_user_paper_position(
        paper_db, user_id=101, session_id=paper_session.id,
        position_id=created["position_id"],
    )
    update = update_paper_position(
        restored, candle_high="106", candle_low="94", mark_price="100",
        fee_rate=".001",
    )
    assert update.ambiguous_intrabar is True
    assert update.fills == ()
    result = persist_paper_update(
        paper_db, user_id=101, session_id=paper_session.id, symbol="BTCUSDT",
        position=restored, update=update,
        event_key="ambiguous-intrabar-event",
        candle_timestamp=datetime(2026, 12, 11, 10, 5, tzinfo=timezone.utc),
        position_id=created["position_id"],
        expected_updated_at=row.updated_at,
    )

    row = paper_db.get(TradingBotPaperPosition, result["position_id"])
    event = paper_db.get(TradingBotPaperEvent, result["event_id"])
    payload = json.loads(event.payload_json)
    assert row.status == "open"
    assert Decimal(json.loads(row.state_json)["remaining_quantity"]) == Decimal("1")
    assert payload["ambiguous_intrabar"] is True
    assert payload["closed"] is False
    assert payload["fill_count"] == 0
    assert payload["fills"] == []


def test_persisted_unrealized_pnl_deducts_estimated_exit_slippage(paper_db):
    paper_session = create_paper_session(paper_db, user_id=101, initial_equity="1000")
    original, entry_fill = open_paper_position(
        side="long", entry_price="100", quantity="1", stop_loss="95",
        take_profits=[("110", "1")], fee_rate="0.0013", margin_usdt="25",
    )
    update = update_paper_position(
        original, candle_high="100", candle_low="100", mark_price="100",
        fee_rate="0.0013", exit_slippage_rate="0.005",
    )
    result = persist_paper_update(
        paper_db, user_id=101, session_id=paper_session.id,
        symbol="BTCUSDT", position=original, entry_fill=entry_fill,
        update=update, event_key="persist-slip-check",
        candle_timestamp=datetime(2026, 12, 11, 10, tzinfo=timezone.utc),
    )
    row = paper_db.get(TradingBotPaperPosition, result["position_id"])
    state = json.loads(row.state_json)
    expected_unrealized = (
        update.unrealized_gross_pnl
        - update.unrealized_exit_fee
        - update.unrealized_exit_slippage
        - update.position.entry_fee_remaining
    )
    assert Decimal(row.unrealized_pnl) == expected_unrealized
    assert Decimal(state["last_unrealized_exit_slippage"]) == update.unrealized_exit_slippage
    assert update.unrealized_exit_slippage > 0


def test_duplicate_candle_event_is_idempotent_and_does_not_duplicate_fills(paper_db):
    paper_session = create_paper_session(paper_db, user_id=101, initial_equity="1000")
    original, entry_fill, update = make_update()
    args = dict(
        user_id=101, session_id=paper_session.id, symbol="BTCUSDT",
        position=original, entry_fill=entry_fill, update=update,
        event_key="candle-unique-1",
        candle_timestamp=datetime(2026, 12, 11, 10, tzinfo=timezone.utc),
    )
    first = persist_paper_update(paper_db, **args)
    paper_db.refresh(paper_session)
    equity_after_first = paper_session.current_equity
    realized_after_first = paper_session.realized_pnl
    unrealized_after_first = paper_session.unrealized_pnl

    # Simulate a worker/API restart: replay from a fresh database session.
    with Session(paper_db.get_bind()) as restarted_db:
        second = persist_paper_update(
            restarted_db,
            **{**args, "position_id": first["position_id"], "entry_fill": None},
        )
        restarted_session = restarted_db.get(type(paper_session), paper_session.id)
        assert restarted_session.current_equity == equity_after_first
        assert restarted_session.realized_pnl == realized_after_first
        assert restarted_session.unrealized_pnl == unrealized_after_first
        assert restarted_db.exec(
            select(func.count()).select_from(TradingBotPaperEvent)
        ).one() == 1
        assert restarted_db.exec(
            select(func.count()).select_from(TradingBotPaperFill)
        ).one() == 2

    assert first["processed"] is True
    assert second["processed"] is False


def test_position_id_cannot_be_used_by_another_user(paper_db):
    owner_session = create_paper_session(paper_db, user_id=101, initial_equity="1000")
    other_session = create_paper_session(paper_db, user_id=202, initial_equity="500")
    original, entry_fill, update = make_update()
    created = persist_paper_update(
        paper_db, user_id=101, session_id=owner_session.id, symbol="BTCUSDT",
        position=original, entry_fill=entry_fill, update=update,
        event_key="owner-event",
        candle_timestamp=datetime(2026, 12, 11, 10, tzinfo=timezone.utc),
    )
    with pytest.raises(PaperPersistenceError, match="paper_position_not_found"):
        persist_paper_update(
            paper_db, user_id=202, session_id=other_session.id, symbol="BTCUSDT",
            position=original, update=update, event_key="other-user-event",
            candle_timestamp=datetime(2026, 12, 11, 10, 5, tzinfo=timezone.utc),
            position_id=created["position_id"],
        )


def test_stopped_session_rejects_new_paper_events(paper_db):
    paper_session = create_paper_session(
        paper_db, user_id=101, initial_equity=Decimal("1000")
    )
    stop_paper_session(paper_db, user_id=101, session_id=paper_session.id)
    original, entry_fill, update = make_update()
    with pytest.raises(PaperPersistenceError, match="paper_session_not_active"):
        persist_paper_update(
            paper_db, user_id=101, session_id=paper_session.id, symbol="BTCUSDT",
            position=original, entry_fill=entry_fill, update=update,
            event_key="after-stop",
            candle_timestamp=datetime(2026, 12, 11, 10, tzinfo=timezone.utc),
        )


def test_user_cannot_stop_another_users_session(paper_db):
    paper_session = create_paper_session(paper_db, user_id=101, initial_equity="1000")
    with pytest.raises(PaperPersistenceError, match="paper_session_not_found"):
        stop_paper_session(paper_db, user_id=202, session_id=paper_session.id)


def test_session_equity_aggregates_all_open_positions(paper_db):
    paper_session = create_paper_session(paper_db, user_id=101, initial_equity="1000")
    first_position, first_entry_fill, first_update = make_update()
    second_position, second_entry_fill = open_paper_position(
        side="long", entry_price="200", quantity="2", stop_loss="190",
        take_profits=[("210", ".5"), ("220", ".5")], fee_rate=".001",
    )
    second_update = update_paper_position(
        second_position, candle_high="202", candle_low="199",
        mark_price="201", fee_rate=".001",
    )
    common = dict(user_id=101, session_id=paper_session.id, timeframe="۵ دقیقه")
    persist_paper_update(
        paper_db, **common, symbol="BTCUSDT", position=first_position,
        entry_fill=first_entry_fill, update=first_update, event_key="aggregate-btc",
        candle_timestamp=datetime(2026, 12, 11, 10, tzinfo=timezone.utc),
    )
    persist_paper_update(
        paper_db, **common, symbol="ETHUSDT", position=second_position,
        entry_fill=second_entry_fill, update=second_update, event_key="aggregate-eth",
        candle_timestamp=datetime(2026, 12, 11, 10, 5, tzinfo=timezone.utc),
    )
    paper_db.refresh(paper_session)
    expected_realized = first_update.net_realized_pnl + second_update.net_realized_pnl
    expected_unrealized = (
        first_update.unrealized_gross_pnl - first_update.unrealized_exit_fee
        - first_update.position.entry_fee_remaining
        + second_update.unrealized_gross_pnl - second_update.unrealized_exit_fee
        - second_update.position.entry_fee_remaining
    )
    expected_equity = Decimal("1000") + first_update.net_equity_pnl + second_update.net_equity_pnl
    assert Decimal(paper_session.realized_pnl) == expected_realized
    assert Decimal(paper_session.unrealized_pnl) == expected_unrealized
    assert Decimal(paper_session.current_equity) == expected_equity


def test_active_session_cannot_stop_while_positions_remain_open(paper_db):
    paper_session = create_paper_session(paper_db, user_id=101, initial_equity="1000")
    original, entry_fill, update = make_update()
    persist_paper_update(
        paper_db, user_id=101, session_id=paper_session.id, symbol="BTCUSDT",
        position=original, entry_fill=entry_fill, update=update,
        event_key="open-before-stop",
        candle_timestamp=datetime(2026, 12, 11, 10, tzinfo=timezone.utc),
    )
    with pytest.raises(PaperPersistenceError, match="paper_session_has_open_positions"):
        stop_paper_session(paper_db, user_id=101, session_id=paper_session.id)



def test_persisted_position_can_be_restored_exactly_after_restart(paper_db):
    paper_session = create_paper_session(paper_db, user_id=101, initial_equity="1000")
    original, entry_fill, update = make_update()
    created = persist_paper_update(
        paper_db, user_id=101, session_id=paper_session.id, symbol="BTCUSDT",
        position=original, entry_fill=entry_fill, update=update,
        event_key="restore-state",
        candle_timestamp=datetime(2026, 12, 11, 10, tzinfo=timezone.utc),
    )
    restored = load_user_paper_position(
        paper_db, user_id=101, session_id=paper_session.id,
        position_id=created["position_id"],
    )
    assert restored == update.position


def test_existing_position_cannot_be_reassigned_to_another_symbol(paper_db):
    paper_session = create_paper_session(paper_db, user_id=101, initial_equity="1000")
    original, entry_fill, update = make_update()
    created = persist_paper_update(
        paper_db, user_id=101, session_id=paper_session.id, symbol="BTCUSDT",
        position=original, entry_fill=entry_fill, update=update,
        event_key="fixed-symbol",
        candle_timestamp=datetime(2026, 12, 11, 10, tzinfo=timezone.utc),
    )
    with pytest.raises(PaperPersistenceError, match="paper_position_identity_mismatch"):
        persist_paper_update(
            paper_db, user_id=101, session_id=paper_session.id, symbol="ETHUSDT",
            position=update.position, update=update, event_key="wrong-symbol",
            candle_timestamp=datetime(2026, 12, 11, 10, 5, tzinfo=timezone.utc),
            position_id=created["position_id"],
        )


def test_position_margin_and_leverage_metadata_survive_restart(paper_db):
    import json

    paper_session = create_paper_session(paper_db, user_id=101, initial_equity="1000")
    original, entry_fill, update = make_update()
    created = persist_paper_update(
        paper_db, user_id=101, session_id=paper_session.id, symbol="BTCUSDT",
        position=original, entry_fill=entry_fill, update=update,
        event_key="risk-metadata",
        candle_timestamp=datetime(2026, 12, 11, 10, tzinfo=timezone.utc),
    )
    row = paper_db.get(TradingBotPaperPosition, created["position_id"])
    legacy_state = json.loads(row.state_json)
    legacy_state.pop("take_profit_filled_quantities", None)
    row.state_json = json.dumps(legacy_state)
    paper_db.add(row)
    paper_db.commit()
    restored = load_user_paper_position(
        paper_db, user_id=101, session_id=paper_session.id,
        position_id=created["position_id"],
    )
    # The fixture has already closed half the position at TP1; only half the margin remains committed.
    assert restored.margin_usdt == Decimal("12.5")
    assert restored.initial_margin_usdt == Decimal("25")
    assert restored.leverage == Decimal("3")
    assert restored.risk_profile == "conservative"
    assert restored.take_profit_filled_quantities == tuple(
        Decimal("0") for _ in restored.take_profits
    )


def test_paper_execution_events_capture_entry_fills_and_net_accounting(paper_db):
    from api.models import TradingBotPaperEvent
    import json

    paper_session = create_paper_session(paper_db, user_id=101, initial_equity="1000")
    original, entry_fill, update = make_update()
    created_at = datetime(2026, 12, 12, 10, tzinfo=timezone.utc)
    result = persist_paper_update(
        paper_db,
        user_id=101,
        session_id=paper_session.id,
        symbol="BTCUSDT",
        position=original,
        entry_fill=entry_fill,
        update=update,
        event_key="paper-entry:1:unique-entry-audit",
        candle_timestamp=created_at,
        entry_mode="automatic",
    )
    event = paper_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.user_id == 101,
            TradingBotPaperEvent.event_key == "paper-entry:1:unique-entry-audit",
        )
    ).one()
    payload = json.loads(event.payload_json)
    assert result["processed"] is True
    assert event.event_type == "paper_entry"
    assert payload["entry_mode"] == "automatic"
    assert payload["candle_timestamp"] == created_at.isoformat()
    assert payload["processed_at"]
    assert event.created_at is not None
    assert payload["fill_count"] == 2
    assert {item["reason"] for item in payload["fills"]} == {"entry", "take_profit"}
    assert payload["remaining_quantity"] == str(update.position.remaining_quantity)
    assert payload["net_realized_pnl"] == str(update.net_realized_pnl)
    assert payload["net_equity_pnl"] == str(update.net_equity_pnl)
    assert payload["renewal_fees_total"] == str(update.position.renewal_fees)


def test_paper_manual_close_event_is_classified_separately(paper_db):
    from api.models import TradingBotPaperEvent

    paper_session = create_paper_session(paper_db, user_id=101, initial_equity="1000")
    original, entry_fill, update = make_update()
    first = persist_paper_update(
        paper_db,
        user_id=101,
        session_id=paper_session.id,
        symbol="BTCUSDT",
        position=original,
        entry_fill=entry_fill,
        update=update,
        event_key="initial-position",
        candle_timestamp=datetime(2026, 12, 12, 10, tzinfo=timezone.utc),
    )
    restored = load_user_paper_position(
        paper_db, user_id=101, session_id=paper_session.id,
        position_id=first["position_id"],
    )
    close_update = update_paper_position(
        restored,
        candle_high="104",
        candle_low="104",
        mark_price="104",
        fee_rate=".001",
        force_close=True,
    )
    persist_paper_update(
        paper_db,
        user_id=101,
        session_id=paper_session.id,
        symbol="BTCUSDT",
        position=restored,
        update=close_update,
        event_key="paper-manual-close:1:2:unique-close-audit",
        candle_timestamp=datetime(2026, 12, 12, 10, 5, tzinfo=timezone.utc),
        position_id=first["position_id"],
    )
    event = paper_db.exec(
        select(TradingBotPaperEvent).where(
            TradingBotPaperEvent.event_key == "paper-manual-close:1:2:unique-close-audit"
        )
    ).one()
    assert event.event_type == "paper_manual_close"



def test_stale_position_update_is_rejected_after_newer_state_was_saved(paper_db):
    from api.models import TradingBotPaperPosition
    from datetime import timedelta

    paper_session = create_paper_session(paper_db, user_id=101, initial_equity="1000")
    original, entry_fill, update = make_update()
    created = persist_paper_update(
        paper_db, user_id=101, session_id=paper_session.id, symbol="BTCUSDT",
        position=original, entry_fill=entry_fill, update=update,
        event_key="stale-version-initial",
        candle_timestamp=datetime(2026, 12, 12, 10, tzinfo=timezone.utc),
    )
    row = paper_db.exec(
        select(TradingBotPaperPosition).where(
            TradingBotPaperPosition.id == created["position_id"]
        )
    ).one()
    stale_version = row.updated_at
    row.updated_at = stale_version + timedelta(seconds=1)
    paper_db.add(row)
    paper_db.commit()

    with pytest.raises(PaperPersistenceError, match="paper_position_changed_during_update"):
        persist_paper_update(
            paper_db, user_id=101, session_id=paper_session.id, symbol="BTCUSDT",
            position=update.position, update=update,
            event_key="stale-version-replay",
            candle_timestamp=datetime(2026, 12, 12, 10, 5, tzinfo=timezone.utc),
            position_id=created["position_id"],
            expected_updated_at=stale_version,
        )



def test_closed_paper_position_cannot_be_resurrected_by_later_update(paper_db):
    paper_session = create_paper_session(paper_db, user_id=101, initial_equity="1000")
    original, entry_fill, first_update = make_update()
    created = persist_paper_update(
        paper_db, user_id=101, session_id=paper_session.id, symbol="BTCUSDT",
        position=original, entry_fill=entry_fill, update=first_update,
        event_key="closed-position-initial",
        candle_timestamp=datetime(2026, 12, 12, 10, tzinfo=timezone.utc),
    )
    restored = load_user_paper_position(
        paper_db, user_id=101, session_id=paper_session.id,
        position_id=created["position_id"],
    )
    close_update = update_paper_position(
        restored, candle_high="104", candle_low="104", mark_price="104",
        fee_rate=".001", force_close=True,
    )
    persist_paper_update(
        paper_db, user_id=101, session_id=paper_session.id, symbol="BTCUSDT",
        position=restored, update=close_update,
        event_key="closed-position-manual-close",
        candle_timestamp=datetime(2026, 12, 12, 10, 5, tzinfo=timezone.utc),
        position_id=created["position_id"],
    )

    with pytest.raises(PaperPersistenceError, match="paper_position_not_open"):
        persist_paper_update(
            paper_db, user_id=101, session_id=paper_session.id, symbol="BTCUSDT",
            position=first_update.position, update=first_update,
            event_key="closed-position-stale-replay",
            candle_timestamp=datetime(2026, 12, 12, 10, 10, tzinfo=timezone.utc),
            position_id=created["position_id"],
        )


@pytest.mark.parametrize(
    ("field", "invalid_value", "error"),
    [
        ("closed", "false", "invalid_closed"),
        ("closed", 0, "invalid_closed"),
        ("move_stop_to_breakeven_after_tp1", "false", "invalid_move_stop_to_breakeven_after_tp1"),
        ("breakeven_activated", 1, "invalid_breakeven_activated"),
        ("stop_triggered", "false", "invalid_stop_triggered"),
        ("executed_take_profits", [True], "invalid_executed_take_profit_index"),
        ("executed_take_profits", ["1"], "invalid_executed_take_profit_index"),
        ("take_profit_filled_quantities", [True, "0", "0"], "invalid_take_profit_fill_ledger"),
        ("take_profit_filled_quantities", ["-0.1", "0", "0"], "invalid_take_profit_fill_ledger"),
    ],
)
def test_paper_position_restore_rejects_coerced_boolean_and_index_state(
    paper_db, field, invalid_value, error
):
    paper_session = create_paper_session(paper_db, user_id=101, initial_equity="1000")
    original, entry_fill, update = make_update()
    result = persist_paper_update(
        paper_db,
        user_id=101,
        session_id=paper_session.id,
        symbol="BTCUSDT",
        position=original,
        entry_fill=entry_fill,
        update=update,
        event_key=f"strict-restore:{field}:{error}",
        candle_timestamp=datetime(2026, 12, 12, 10, tzinfo=timezone.utc),
    )
    row = paper_db.get(TradingBotPaperPosition, result["position_id"])
    payload = json.loads(row.state_json)
    payload[field] = invalid_value
    row.state_json = json.dumps(payload)
    paper_db.add(row)
    paper_db.commit()

    with pytest.raises(PaperPersistenceError, match=error):
        load_user_paper_position(
            paper_db,
            user_id=101,
            session_id=paper_session.id,
            position_id=result["position_id"],
        )


def test_position_history_pagination_and_counts_include_all_rows(paper_db):
    paper_session = create_paper_session(
        paper_db, user_id=101, initial_equity="1000"
    )
    now = datetime(2026, 12, 17, tzinfo=timezone.utc)
    paper_db.add_all([
        TradingBotPaperPosition(
            user_id=101,
            session_id=paper_session.id,
            symbol=f"COIN{index}USDT",
            timeframe="۱۵ دقیقه",
            side="long",
            status="closed" if index < 3 else "open",
            state_json="{}",
            opened_at=now,
            updated_at=now.replace(minute=index),
            closed_at=now if index < 3 else None,
        )
        for index in range(5)
    ])
    paper_db.commit()

    first_page = list_user_paper_positions(
        paper_db, user_id=101, session_id=paper_session.id,
        status="closed", limit=2, offset=0,
    )
    second_page = list_user_paper_positions(
        paper_db, user_id=101, session_id=paper_session.id,
        status="closed", limit=2, offset=2,
    )

    assert len(first_page) == 2
    assert len(second_page) == 1
    assert count_user_paper_positions(
        paper_db, user_id=101, session_id=paper_session.id, status="closed"
    ) == 3
    assert count_user_paper_positions(
        paper_db, user_id=101, session_id=paper_session.id, status="open"
    ) == 2
    assert count_user_paper_positions(
        paper_db, user_id=202, session_id=paper_session.id
    ) == 0

def test_position_history_uses_numeric_pnl_sort_and_stable_pagination(paper_db):
    paper_session = create_paper_session(
        paper_db, user_id=101, initial_equity="1000"
    )
    now = datetime(2026, 12, 17, tzinfo=timezone.utc)
    paper_db.add_all([
        TradingBotPaperPosition(
            user_id=101,
            session_id=paper_session.id,
            symbol=f"COIN{index}USDT",
            timeframe="۱۵ دقیقه",
            side="long",
            status="closed",
            state_json="{}",
            realized_pnl=value,
            net_equity_pnl=value,
            opened_at=now,
            updated_at=now,
            closed_at=now,
        )
        for index, value in enumerate(("10", "2", "-1"))
    ])
    paper_db.commit()

    ascending = list_user_paper_positions(
        paper_db, user_id=101, session_id=paper_session.id,
        status="closed", limit=2, offset=0,
        sort_by="net_equity_pnl", sort_direction="asc",
    )
    next_page = list_user_paper_positions(
        paper_db, user_id=101, session_id=paper_session.id,
        status="closed", limit=2, offset=2,
        sort_by="net_equity_pnl", sort_direction="asc",
    )

    assert [row.net_equity_pnl for row in ascending] == ["-1", "2"]
    assert [row.net_equity_pnl for row in next_page] == ["10"]



def test_position_cost_snapshot_cannot_be_replaced_after_entry(paper_db):
    from services.trading_bot_paper_persistence import PaperPersistenceError

    paper_session = create_paper_session(paper_db, user_id=101, initial_equity="1000")
    original, entry_fill, update = make_update()
    snapshot = {
        "version": 1,
        "fee_rate": "0.001",
        "exit_slippage_rate": "0.0005",
        "captured_at": "2026-12-11T10:00:00+00:00",
        "source": "confirmed_session_settings",
    }
    created = persist_paper_update(
        paper_db, user_id=101, session_id=paper_session.id, symbol="BTCUSDT",
        position=original, entry_fill=entry_fill, update=update,
        event_key="immutable-cost-snapshot-entry",
        candle_timestamp=datetime(2026, 12, 11, 10, tzinfo=timezone.utc),
        cost_profile_snapshot=snapshot,
    )
    changed = {**snapshot, "fee_rate": "0.02"}
    with pytest.raises(PaperPersistenceError, match="position_cost_snapshot_immutable"):
        persist_paper_update(
            paper_db, user_id=101, session_id=paper_session.id, symbol="BTCUSDT",
            position=update.position, update=update,
            event_key="immutable-cost-snapshot-overwrite",
            candle_timestamp=datetime(2026, 12, 11, 10, 5, tzinfo=timezone.utc),
            position_id=created["position_id"],
            cost_profile_snapshot=changed,
        )


def test_quote_update_persists_without_advancing_candle_watermark(paper_db):
    paper_session = create_paper_session(paper_db, user_id=101, initial_equity="1000")
    original, entry_fill = open_paper_position(
        side="long", entry_price="100", quantity="1", stop_loss="95",
        take_profits=[("110", "1")], fee_rate=".001",
    )
    initial_update = update_paper_position(
        original, candle_high="101", candle_low="99", mark_price="100",
        fee_rate=".001",
    )
    candle_at = datetime(2026, 12, 18, 10, tzinfo=timezone.utc)
    created = persist_paper_update(
        paper_db, user_id=101, session_id=paper_session.id, symbol="BTCUSDT",
        position=original, entry_fill=entry_fill, update=initial_update,
        event_key="quote-watermark-entry",
        candle_timestamp=candle_at,
    )
    row = paper_db.get(TradingBotPaperPosition, created["position_id"])
    quote_at = datetime(2026, 12, 18, 10, 0, 2, tzinfo=timezone.utc)
    result = persist_paper_update(
        paper_db, user_id=101, session_id=paper_session.id, symbol="BTCUSDT",
        position=initial_update.position, update=initial_update,
        event_key="quote-watermark-update",
        candle_timestamp=quote_at,
        position_id=created["position_id"],
        expected_updated_at=row.updated_at,
        update_source="quote",
    )
    row = paper_db.get(TradingBotPaperPosition, created["position_id"])
    state = json.loads(row.state_json)
    event = paper_db.get(TradingBotPaperEvent, result["event_id"])
    payload = json.loads(event.payload_json)
    assert result["processed"] is True
    assert state["last_candle_closed_at"] == candle_at.isoformat()
    assert state["last_quote_exit_at"] == quote_at.isoformat()
    assert event.event_type == "quote_exit"
    assert payload["quote_timestamp"] == quote_at.isoformat()
    assert "candle_timestamp" not in payload


def test_quote_update_requires_existing_position(paper_db):
    paper_session = create_paper_session(paper_db, user_id=101, initial_equity="1000")
    original, _, update = make_update()
    with pytest.raises(PaperPersistenceError, match="quote_update_requires_existing_position"):
        persist_paper_update(
            paper_db, user_id=101, session_id=paper_session.id, symbol="BTCUSDT",
            position=update.position, update=update,
            event_key="quote-without-position",
            candle_timestamp=datetime(2026, 12, 18, 10, tzinfo=timezone.utc),
            update_source="quote",
        )


def test_triggered_quote_stop_survives_persistence_and_restart(paper_db):
    from dataclasses import replace

    paper_session = create_paper_session(paper_db, user_id=101, initial_equity="1000")
    original, entry_fill = open_paper_position(
        side="long", entry_price="100", quantity="1", stop_loss="95",
        take_profits=[("110", "1")], fee_rate=".001",
    )
    initial_update = update_paper_position(
        original, candle_high="101", candle_low="99", mark_price="100",
        fee_rate=".001",
    )
    candle_at = datetime(2026, 12, 18, 10, tzinfo=timezone.utc)
    created = persist_paper_update(
        paper_db, user_id=101, session_id=paper_session.id, symbol="BTCUSDT",
        position=original, entry_fill=entry_fill, update=initial_update,
        event_key="stop-latch-entry", candle_timestamp=candle_at,
    )
    row = paper_db.get(TradingBotPaperPosition, created["position_id"])
    triggered_position = replace(initial_update.position, stop_triggered=True)
    triggered_update = replace(initial_update, position=triggered_position)
    persist_paper_update(
        paper_db, user_id=101, session_id=paper_session.id, symbol="BTCUSDT",
        position=triggered_position, update=triggered_update,
        event_key="stop-latch-quote", candle_timestamp=candle_at.replace(second=2),
        position_id=created["position_id"], expected_updated_at=row.updated_at,
        update_source="quote",
    )
    restored = load_user_paper_position(
        paper_db, user_id=101, session_id=paper_session.id,
        position_id=created["position_id"],
    )
    assert restored.stop_triggered is True


def test_decimal_rejects_non_finite_take_profit_values():
    from services.trading_bot_paper_persistence import _decimal

    with pytest.raises(PaperPersistenceError):
        _decimal("NaN", "take_profit_price", positive=True)
    with pytest.raises(PaperPersistenceError):
        _decimal("Infinity", "take_profit_ratio")


def test_load_user_paper_position_rejects_non_finite_take_profit(paper_db):
    paper_session = create_paper_session(paper_db, user_id=101, initial_equity="1000")
    original, entry_fill, update = make_update()
    created = persist_paper_update(
        paper_db,
        user_id=101,
        session_id=paper_session.id,
        symbol="BTCUSDT",
        position=original,
        entry_fill=entry_fill,
        update=update,
        event_key="nan-take-profit-seed",
        candle_timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    row = paper_db.get(TradingBotPaperPosition, created["position_id"])
    state = json.loads(row.state_json)
    state["take_profits"][0]["price"] = "NaN"
    row.state_json = json.dumps(state)
    paper_db.add(row)
    paper_db.commit()

    with pytest.raises(PaperPersistenceError):
        load_user_paper_position(
            paper_db,
            user_id=101,
            session_id=paper_session.id,
            position_id=created["position_id"],
        )
