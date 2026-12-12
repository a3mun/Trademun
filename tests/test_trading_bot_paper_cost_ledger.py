from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, func
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, select

from api.models import TradingBotPaperCostEvent, TradingBotPaperSession, User
from services.trading_bot_paper_cost_ledger import (
    PaperCostLedgerError,
    append_paper_cost_event,
    list_user_paper_cost_events,
)
from services.trading_bot_paper_persistence import create_paper_session


@pytest.fixture
def cost_db():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            User(id=101, phone="09120000101", is_active=True),
            User(id=202, phone="09120000202", is_active=True),
        ])
        db.commit()
        yield db
    engine.dispose()


def _session(db, user_id=101):
    return create_paper_session(db, user_id=user_id, initial_equity="1000.00")


def _snapshot_args(session_id, **overrides):
    args = {
        "user_id": 101,
        "session_id": session_id,
        "idempotency_key": "nobitex:position:128:2026-12-12T12:00:00Z",
        "event_kind": "evidence_snapshot",
        "cost_type": "renewal_fee",
        "source": "nobitex_margin_read_api",
        "evidence": {
            "position_id": 128,
            "positionFeeRate": "0.001",
            "extensionFee": "0.25",
            "currency": "USDT",
            "pool_status": "active",
        },
        "observed_at": datetime(2026, 12, 12, 12, tzinfo=timezone.utc),
    }
    args.update(overrides)
    return args


def test_cost_snapshot_is_idempotent_and_never_changes_paper_equity(cost_db):
    session = _session(cost_db)
    before_equity = session.current_equity
    first, created = append_paper_cost_event(cost_db, **_snapshot_args(session.id))
    replay, replay_created = append_paper_cost_event(cost_db, **_snapshot_args(session.id))

    assert created is True
    assert replay_created is False
    assert first.id == replay.id
    assert first.amount is None
    assert first.currency is None
    cost_db.refresh(session)
    assert session.current_equity == before_equity
    assert session.realized_pnl == "0"
    assert cost_db.exec(
        select(func.count()).select_from(TradingBotPaperCostEvent)
    ).one() == 1


def test_same_cost_idempotency_key_with_different_payload_is_rejected(cost_db):
    session = _session(cost_db)
    append_paper_cost_event(cost_db, **_snapshot_args(session.id))
    changed = _snapshot_args(
        session.id,
        evidence={"position_id": 128, "extensionFee": "0.30"},
    )
    with pytest.raises(PaperCostLedgerError, match="cost_idempotency_payload_mismatch"):
        append_paper_cost_event(cost_db, **changed)


def test_verified_charge_requires_reference_positive_amount_and_currency(cost_db):
    session = _session(cost_db)
    base = _snapshot_args(
        session.id,
        idempotency_key="verified-renewal-128",
        event_kind="verified_charge",
        amount=Decimal("0.2500"),
        currency="usdt",
        verification_reference="exchange-ledger:txn-991",
        occurred_at=datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc),
    )
    row, created = append_paper_cost_event(cost_db, **base)
    assert created is True
    assert row.amount == "0.2500"
    assert row.currency == "USDT"
    assert row.verification_reference == "exchange-ledger:txn-991"

    with pytest.raises(PaperCostLedgerError, match="verified_charge_requires"):
        append_paper_cost_event(
            cost_db,
            **{
                **base,
                "idempotency_key": "missing-proof",
                "verification_reference": None,
            },
        )
    with pytest.raises(PaperCostLedgerError, match="invalid_cost_amount"):
        append_paper_cost_event(
            cost_db, **{**base, "idempotency_key": "zero-charge", "amount": "0"}
        )


def test_snapshot_cannot_be_submitted_as_a_debit(cost_db):
    session = _session(cost_db)
    with pytest.raises(PaperCostLedgerError, match="snapshot_cannot_be_a_charge"):
        append_paper_cost_event(
            cost_db, **_snapshot_args(session.id, amount="0.25", currency="USDT")
        )


def test_cost_events_are_isolated_by_user_and_session(cost_db):
    owner_session = _session(cost_db, 101)
    other_session = _session(cost_db, 202)
    append_paper_cost_event(cost_db, **_snapshot_args(owner_session.id))
    assert len(list_user_paper_cost_events(
        cost_db, user_id=101, session_id=owner_session.id
    )) == 1
    assert list_user_paper_cost_events(
        cost_db, user_id=202, session_id=other_session.id
    ) == []
    assert list_user_paper_cost_events(
        cost_db, user_id=202, session_id=owner_session.id
    ) == []


def test_cost_event_rejects_naive_timestamps_and_foreign_session(cost_db):
    session = _session(cost_db)
    with pytest.raises(PaperCostLedgerError, match="observed_at_must_be_timezone_aware"):
        append_paper_cost_event(
            cost_db,
            **_snapshot_args(
                session.id, observed_at=datetime(2026, 12, 12, 12)
            ),
        )
    with pytest.raises(PaperCostLedgerError, match="paper_session_not_found"):
        append_paper_cost_event(
            cost_db, **_snapshot_args(999999)
        )


def test_verified_charge_is_recorded_but_not_double_applied_to_session_pnl(cost_db):
    session = _session(cost_db)
    args = _snapshot_args(
        session.id,
        idempotency_key="verified-fee-no-auto-post",
        event_kind="verified_charge",
        cost_type="pool_share",
        amount="1.25",
        currency="USDT",
        verification_reference="exchange-ledger:pool-123",
    )
    append_paper_cost_event(cost_db, **args)
    cost_db.refresh(session)
    assert session.current_equity == "1000.00"
    assert session.realized_pnl == "0"
    assert session.unrealized_pnl == "0"



def test_cost_ledger_rows_cannot_be_updated_or_deleted_through_orm(cost_db):
    session = _session(cost_db)
    row, _ = append_paper_cost_event(cost_db, **_snapshot_args(session.id))
    row.source = "rewritten"
    cost_db.add(row)
    with pytest.raises(ValueError, match="paper_cost_events_are_immutable"):
        cost_db.flush()
    cost_db.rollback()

    persisted = cost_db.get(TradingBotPaperCostEvent, row.id)
    with pytest.raises(ValueError, match="paper_cost_events_are_immutable"):
        cost_db.delete(persisted)
        cost_db.flush()
    cost_db.rollback()
