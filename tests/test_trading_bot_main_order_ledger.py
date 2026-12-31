from datetime import datetime, timedelta, timezone

import json

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from api.models import User, TradingBotMainOrder, TradingBotMainOrderEvent
from services.trading_bot_main_order_ledger import (
    MainOrderLedgerError,
    PENDING,
    SUBMISSION_UNKNOWN,
    SUBMITTING,
    claim_main_order_submission,
    claim_confirmed_main_order_submission,
    confirm_main_order_review,
    create_pending_main_order,
    create_review_draft_main_order,
    get_user_main_order,
    has_unresolved_user_main_orders,
    list_user_main_orders,
    mark_main_order_submission_unknown,
    mark_main_order_submitted,
    mark_main_order_oco_failure,
    persist_main_order_oco_plan,
    record_main_order_reconciliation,
    record_main_order_oco_pair_result,
    reconcile_main_order_oco_pair_snapshot,
    request_main_order_oco_pair_cancel,
)


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(
        engine,
        tables=[User.__table__, TradingBotMainOrder.__table__, TradingBotMainOrderEvent.__table__],
    )
    with Session(engine) as session:
        session.add(User(id=1, phone="10000000001"))
        session.add(User(id=2, phone="10000000002"))
        session.commit()
        yield session
    engine.dispose()


def prepare(session, *, user_id=1, key="idem-key-00000001", ref="main-ref-00000001", now=None):
    current = now or datetime.now(timezone.utc)
    return create_pending_main_order(
        session,
        user_id=user_id,
        idempotency_key=key,
        client_reference=ref,
        market_symbol="BTCUSDT",
        timeframe="15m",
        direction="long",
        leverage="2.5",
        request_payload={"amount": "0.001", "price": "90000", "side": "buy"},
        confirmation_token="a" * 48,
        expires_at=current + timedelta(minutes=3),
        now=current,
    )


def test_prepare_is_idempotent_and_user_scoped(db_session):
    order, created = prepare(db_session)
    duplicate, created_again = prepare(db_session)
    db_session.commit()

    assert created is True
    assert created_again is False
    assert duplicate.id == order.id
    assert duplicate.state == PENDING
    events = db_session.query(TradingBotMainOrderEvent).filter_by(order_id=order.id).all()
    assert [event.event_type for event in events] == ["confirmation_prepared"]

    other_user_order, other_user_created = prepare(db_session, user_id=2)
    assert other_user_created is True
    assert other_user_order.user_id == 2
    assert other_user_order.id != order.id


def test_list_user_main_orders_is_paginated_and_user_scoped(db_session):
    first, _ = prepare(db_session, key="idem-key-user1-0001", ref="main-ref-user1-0001")
    second, _ = prepare(db_session, key="idem-key-user1-0002", ref="main-ref-user1-0002")
    other_user, _ = prepare(
        db_session,
        user_id=2,
        key="idem-key-user2-0001",
        ref="main-ref-user2-0001",
    )
    db_session.commit()

    page_one, has_more = list_user_main_orders(
        db_session, user_id=1, limit=1, offset=0
    )
    page_two, has_more_two = list_user_main_orders(
        db_session, user_id=1, limit=1, offset=1
    )
    other_page, other_has_more = list_user_main_orders(
        db_session, user_id=2, limit=10, offset=0
    )

    assert [row.id for row in page_one] == [second.id]
    assert has_more is True
    assert [row.id for row in page_two] == [first.id]
    assert has_more_two is False
    assert [row.id for row in other_page] == [other_user.id]
    assert other_has_more is False


def test_unresolved_main_order_gate_blocks_only_nonterminal_lifecycles(db_session):
    pending, _ = prepare(
        db_session,
        key="idem-key-unresolved-0001",
        ref="main-ref-unresolved-0001",
    )
    other_user, _ = prepare(
        db_session,
        user_id=2,
        key="idem-key-unresolved-0002",
        ref="main-ref-unresolved-0002",
    )
    db_session.commit()

    pending.state = "submitted"
    db_session.add(pending)
    db_session.commit()

    assert has_unresolved_user_main_orders(db_session, user_id=1) is True
    assert has_unresolved_user_main_orders(db_session, user_id=2) is False

    pending.state = "protection_active"
    db_session.add(pending)
    db_session.commit()
    assert has_unresolved_user_main_orders(db_session, user_id=1) is False
    assert other_user.user_id == 2


def test_prepare_rejects_reusing_idempotency_key_for_different_payload(db_session):
    prepare(db_session)
    db_session.commit()
    with pytest.raises(MainOrderLedgerError, match="idempotency_conflict"):
        create_pending_main_order(
            db_session, user_id=1, idempotency_key="idem-key-00000001",
            client_reference="main-ref-00000002", market_symbol="BTCUSDT",
            timeframe="15m", direction="long", leverage="2.5",
            request_payload={"amount": "0.002"}, confirmation_token="b" * 48,
            expires_at=datetime(2026, 12, 27, 0, 3, tzinfo=timezone.utc),
            now=datetime(2026, 12, 27, tzinfo=timezone.utc),
        )


def test_confirmation_is_locked_by_default_and_does_not_mutate_order(db_session):
    order, _ = prepare(db_session)
    db_session.commit()
    with pytest.raises(MainOrderLedgerError, match="main_execution_locked"):
        claim_main_order_submission(
            db_session, order_id=order.id, user_id=1,
            confirmation_token="a" * 48,
            manual_approval_required=True, live_orders_enabled=False,
            execution_authorized=False,
        )
    db_session.refresh(order)
    assert order.state == PENDING
    assert order.confirmation_hash is not None


def test_confirmation_is_one_time_and_wrong_user_cannot_claim(db_session):
    order, _ = prepare(db_session)
    db_session.commit()
    flags = {
        "manual_approval_required": True,
        "live_orders_enabled": True,
        "execution_authorized": True,
    }
    with pytest.raises(MainOrderLedgerError, match="main_order_not_found"):
        claim_main_order_submission(
            db_session, order_id=order.id, user_id=2,
            confirmation_token="a" * 48, **flags,
        )

    claimed = claim_main_order_submission(
        db_session, order_id=order.id, user_id=1,
        confirmation_token="a" * 48, **flags,
    )
    db_session.commit()
    assert claimed.state == SUBMITTING
    assert claimed.confirmation_hash is None

    with pytest.raises(MainOrderLedgerError, match="main_order_not_confirmable"):
        claim_main_order_submission(
            db_session, order_id=order.id, user_id=1,
            confirmation_token="a" * 48, **flags,
        )


def test_user_confirmation_is_one_time_and_does_not_authorize_execution(db_session):
    order, _ = prepare(db_session)
    db_session.commit()

    confirmed = confirm_main_order_review(
        db_session, order_id=order.id, user_id=1, confirmation_token="a" * 48,
    )
    db_session.commit()
    assert confirmed.state == "confirmed"
    assert confirmed.confirmation_hash is None
    assert confirmed.confirmation_expires_at is not None
    event = db_session.query(TradingBotMainOrderEvent).filter_by(
        order_id=order.id, event_type="user_confirmation_received",
    ).one()
    assert json.loads(event.payload_json)["execution_authorized"] is False

    with pytest.raises(MainOrderLedgerError, match="main_order_not_confirmable"):
        confirm_main_order_review(
            db_session, order_id=order.id, user_id=1, confirmation_token="a" * 48,
        )


def test_confirmed_order_submission_remains_locked_until_both_owner_gates_are_true(db_session):
    order, _ = prepare(db_session)
    db_session.commit()
    confirm_main_order_review(
        db_session, order_id=order.id, user_id=1, confirmation_token="a" * 48,
    )
    db_session.commit()

    with pytest.raises(MainOrderLedgerError, match="main_execution_locked"):
        claim_confirmed_main_order_submission(
            db_session, order_id=order.id, user_id=1,
            manual_approval_required=True, live_orders_enabled=False,
            execution_authorized=False,
        )
    db_session.refresh(order)
    assert order.state == "confirmed"

    claimed = claim_confirmed_main_order_submission(
        db_session, order_id=order.id, user_id=1,
        manual_approval_required=True, live_orders_enabled=True,
        execution_authorized=True,
    )
    db_session.commit()
    assert claimed.state == SUBMITTING
    with pytest.raises(MainOrderLedgerError, match="main_order_not_confirmed"):
        claim_confirmed_main_order_submission(
            db_session, order_id=order.id, user_id=1,
            manual_approval_required=True, live_orders_enabled=True,
            execution_authorized=True,
        )


def test_invalid_token_and_expired_confirmation_are_rejected(db_session):
    now = datetime(2026, 12, 27, tzinfo=timezone.utc)
    order, _ = prepare(db_session, now=now)
    db_session.commit()
    flags = {
        "manual_approval_required": True,
        "live_orders_enabled": True,
        "execution_authorized": True,
    }
    with pytest.raises(MainOrderLedgerError, match="confirmation_token_invalid"):
        claim_main_order_submission(
            db_session, order_id=order.id, user_id=1,
            confirmation_token="c" * 48, now=now, **flags,
        )
    with pytest.raises(MainOrderLedgerError, match="confirmation_expired"):
        claim_main_order_submission(
            db_session, order_id=order.id, user_id=1,
            confirmation_token="a" * 48, now=now + timedelta(minutes=4), **flags,
        )
    db_session.refresh(order)
    assert order.state == PENDING


def test_ambiguous_submission_is_terminal_for_submission_attempt(db_session):
    order, _ = prepare(db_session)
    db_session.commit()
    claim_main_order_submission(
        db_session, order_id=order.id, user_id=1,
        confirmation_token="a" * 48,
        manual_approval_required=True, live_orders_enabled=True,
        execution_authorized=True,
    )
    unknown = mark_main_order_submission_unknown(
        db_session, order_id=order.id, user_id=1, error_code="nobitex_request_timeout",
    )
    db_session.commit()

    assert unknown.state == SUBMISSION_UNKNOWN
    with pytest.raises(MainOrderLedgerError, match="main_order_invalid_transition"):
        mark_main_order_submission_unknown(
            db_session, order_id=order.id, user_id=1, error_code="retry",
        )



def test_submitted_order_persists_only_safe_exchange_metadata(db_session):
    order, _ = prepare(db_session)
    db_session.commit()
    claim_main_order_submission(
        db_session, order_id=order.id, user_id=1,
        confirmation_token="a" * 48,
        manual_approval_required=True, live_orders_enabled=True,
        execution_authorized=True,
    )
    submitted = mark_main_order_submitted(
        db_session, order_id=order.id, user_id=1, entry_order_id=901,
        response_payload={
            "status": "ok",
            "order": {"id": 901, "privateNote": "must-not-persist"},
            "apiKey": "must-not-persist",
        },
    )
    db_session.commit()
    assert submitted.entry_order_id == 901
    assert submitted.response_json == '{"order_id":901,"status":"ok"}'
    assert "must-not-persist" not in submitted.response_json



def test_prepare_rejects_leverage_above_supported_ceiling(db_session):
    with pytest.raises(MainOrderLedgerError, match="invalid_leverage"):
        create_pending_main_order(
            db_session, user_id=1, idempotency_key="idem-key-00000002",
            client_reference="main-ref-00000002", market_symbol="BTCUSDT",
            timeframe="15m", direction="long", leverage="10.5",
            request_payload={"amount": "0.001"}, confirmation_token="d" * 48,
            expires_at=datetime(2026, 12, 27, 0, 3, tzinfo=timezone.utc),
            now=datetime(2026, 12, 27, tzinfo=timezone.utc),
        )



def test_review_draft_is_read_only_and_has_no_confirmation_material(db_session):
    payload = {
        "risk_preview": {
            "quantity": "0.001",
            "entry_average_fill_price": "90000",
            "exit_depth_checked": False,
            "final_risk_checked": False,
            "ready_for_manual_review": False,
            "execution_authorized": False,
        }
    }
    order, created = create_review_draft_main_order(
        db_session,
        user_id=1,
        idempotency_key="review-key-000001",
        client_reference="review-ref-000001",
        market_symbol="BTCUSDT",
        timeframe="15m",
        direction="long",
        leverage="2.5",
        review_payload=payload,
    )
    db_session.commit()

    assert created is True
    assert order.state == "review_required"
    assert order.confirmation_hash is None
    assert order.confirmation_expires_at is None
    assert get_user_main_order(db_session, order_id=order.id, user_id=1).id == order.id
    assert get_user_main_order(db_session, order_id=order.id, user_id=2) is None
    event = db_session.query(TradingBotMainOrderEvent).filter_by(order_id=order.id).one()
    assert event.event_type == "risk_review_prepared"


def test_review_draft_is_idempotent_and_cannot_be_promoted_by_duplicate(db_session):
    payload = {"risk_preview": {"quantity": "0.001", "ready_for_manual_review": False}}
    kwargs = {
        "user_id": 1,
        "idempotency_key": "review-key-000002",
        "client_reference": "review-ref-000002",
        "market_symbol": "BTCUSDT",
        "timeframe": "15m",
        "direction": "long",
        "leverage": "2.5",
        "review_payload": payload,
    }
    first, created = create_review_draft_main_order(db_session, **kwargs)
    duplicate, created_again = create_review_draft_main_order(
        db_session,
        **{
            **kwargs,
            "client_reference": "review-ref-000003",
            "review_payload": {"risk_preview": {"quantity": "0.002", "ready_for_manual_review": False}},
        },
    )
    db_session.commit()

    assert created is True
    assert created_again is False
    assert duplicate.id == first.id
    assert duplicate.state == "review_required"
    assert duplicate.confirmation_hash is None
    assert duplicate.request_json == first.request_json
    with pytest.raises(MainOrderLedgerError, match="idempotency_conflict"):
        create_pending_main_order(
            db_session,
            user_id=1,
            idempotency_key=kwargs["idempotency_key"],
            client_reference="review-ref-000004",
            market_symbol="BTCUSDT",
            timeframe="15m",
            direction="long",
            leverage="2.5",
            request_payload=payload,
            confirmation_token="e" * 48,
            expires_at=datetime(2026, 12, 27, 0, 3, tzinfo=timezone.utc),
            now=datetime(2026, 12, 27, tzinfo=timezone.utc),
        )



def test_invalid_exchange_response_does_not_advance_submission_state(db_session):
    order, _ = prepare(db_session)
    db_session.commit()
    claim_main_order_submission(
        db_session, order_id=order.id, user_id=1,
        confirmation_token="a" * 48,
        manual_approval_required=True, live_orders_enabled=True,
        execution_authorized=True,
    )
    with pytest.raises(MainOrderLedgerError, match="invalid_exchange_response"):
        mark_main_order_submitted(
            db_session, order_id=order.id, user_id=1,
            entry_order_id=902, response_payload=["unexpected"],
        )
    db_session.refresh(order)
    assert order.state == SUBMITTING
    assert order.entry_order_id is None


def test_unknown_exchange_status_is_sanitized(db_session):
    order, _ = prepare(db_session)
    db_session.commit()
    claim_main_order_submission(
        db_session, order_id=order.id, user_id=1,
        confirmation_token="a" * 48,
        manual_approval_required=True, live_orders_enabled=True,
        execution_authorized=True,
    )
    submitted = mark_main_order_submitted(
        db_session, order_id=order.id, user_id=1,
        entry_order_id=903, response_payload={"status": "sensitive-detail"},
    )
    db_session.commit()
    assert submitted.response_json == '{"order_id":903,"status":"unknown"}'



def submit_for_reconciliation(session):
    order, _ = prepare(session)
    session.commit()
    claim_main_order_submission(
        session, order_id=order.id, user_id=1,
        confirmation_token="a" * 48,
        manual_approval_required=True, live_orders_enabled=True,
        execution_authorized=True,
    )
    mark_main_order_submitted(
        session, order_id=order.id, user_id=1,
        entry_order_id=901, response_payload={"status": "ok"},
    )
    session.commit()
    return order


def test_reconciliation_persists_unique_position_association(db_session):
    order = submit_for_reconciliation(db_session)
    result = record_main_order_reconciliation(
        db_session, order_id=order.id, user_id=1,
        reconciliation={
            "state": "position_open_unprotected",
            "position_id": 9901,
            "matched_amount": "0.001",
            "order_status": "done",
            "position_status": "open",
        },
    )
    db_session.commit()
    assert result.state == "position_open_unprotected"
    assert result.position_id == 9901
    assert result.last_reconciled_at is not None


def test_ambiguous_position_match_blocks_progress_until_reconciled(db_session):
    order = submit_for_reconciliation(db_session)
    result = record_main_order_reconciliation(
        db_session, order_id=order.id, user_id=1,
        reconciliation={
            "state": "position_match_ambiguous",
            "position_id": None,
            "matched_amount": "0.001",
            "candidate_count": 2,
        },
    )
    db_session.commit()
    assert result.state == "reconciliation_required"
    assert result.position_id is None
    assert result.last_error_code == "position_match_ambiguous"


def test_incomplete_snapshot_cannot_regress_associated_position(db_session):
    order = submit_for_reconciliation(db_session)
    associated = record_main_order_reconciliation(
        db_session, order_id=order.id, user_id=1,
        reconciliation={"state": "position_open_unprotected", "position_id": 9901},
    )
    assert associated.position_id == 9901

    regressed = record_main_order_reconciliation(
        db_session, order_id=order.id, user_id=1,
        reconciliation={"state": "awaiting_fill"},
    )
    db_session.commit()

    assert regressed.state == "reconciliation_required"
    assert regressed.position_id == 9901
    assert regressed.last_error_code == "position_snapshot_disagrees"
    events = db_session.query(TradingBotMainOrderEvent).filter_by(order_id=order.id).all()
    assert events[-1].event_type == "position_snapshot_disagreement"
    assert '"retained_position_id":9901' in events[-1].payload_json



def test_canceled_unfilled_entry_is_persisted_as_terminal_state(db_session):
    order = submit_for_reconciliation(db_session)
    result = record_main_order_reconciliation(
        db_session,
        order_id=order.id,
        user_id=1,
        reconciliation={
            "state": "entry_canceled_unfilled",
            "order_status": "canceled",
            "matched_amount": "0",
            "remaining_amount": "0.001",
        },
    )
    db_session.commit()

    assert result.state == "entry_canceled_unfilled"
    assert result.entry_order_id is not None
    assert result.last_error_code is None
    events = db_session.query(TradingBotMainOrderEvent).filter_by(order_id=order.id).all()
    assert events[-1].event_type == "position_reconciliation"


def test_canceled_unfilled_snapshot_cannot_erase_an_associated_position(db_session):
    order = submit_for_reconciliation(db_session)
    associated = record_main_order_reconciliation(
        db_session,
        order_id=order.id,
        user_id=1,
        reconciliation={"state": "position_open_unprotected", "position_id": 9901},
    )
    contradictory = record_main_order_reconciliation(
        db_session,
        order_id=order.id,
        user_id=1,
        reconciliation={"state": "entry_canceled_unfilled", "order_status": "canceled"},
    )
    db_session.commit()

    assert associated.position_id == 9901
    assert contradictory.state == "reconciliation_required"
    assert contradictory.position_id == 9901
    assert contradictory.last_error_code == "position_snapshot_disagrees"


def test_oco_plan_is_persisted_as_non_executable_three_pair_snapshot(db_session):
    order = submit_for_reconciliation(db_session)
    record_main_order_reconciliation(
        db_session, order_id=order.id, user_id=1,
        reconciliation={"state": "position_open_unprotected", "position_id": 9901},
    )
    plan = {
        "position_id": 9901, "total_liability": "0.0010000000",
        "sum_of_leg_amounts": "0.0010000000",
        "execution_authorized": False, "orders_submitted": False,
        "legs": [
            {"target": "TP1", "amount": "0.0005000000", "price": "102", "stopPrice": "98", "stopLimitPrice": "97", "close_side": "sell"},
            {"target": "TP2", "amount": "0.0003000000", "price": "104", "stopPrice": "98", "stopLimitPrice": "97", "close_side": "sell"},
            {"target": "TP3", "amount": "0.0002000000", "price": "106", "stopPrice": "98", "stopLimitPrice": "97", "close_side": "sell"},
        ],
    }
    stored, created = persist_main_order_oco_plan(db_session, order_id=order.id, user_id=1, plan=plan)
    db_session.commit()

    assert created is True
    assert stored.state == "protection_planned"
    assert stored.position_id == 9901
    import json
    pairs = json.loads(stored.exit_orders_json)
    assert [pair["target"] for pair in pairs] == ["TP1", "TP2", "TP3"]
    assert all(pair["state"] == "planned" and pair["exchange_order_ids"] == [] for pair in pairs)
    event = db_session.query(TradingBotMainOrderEvent).filter_by(order_id=order.id).order_by(TradingBotMainOrderEvent.id.desc()).first()
    assert event.event_type == "oco_plan_persisted"


def test_oco_plan_is_idempotent_and_immutable(db_session):
    order = submit_for_reconciliation(db_session)
    record_main_order_reconciliation(
        db_session, order_id=order.id, user_id=1,
        reconciliation={"state": "position_open_unprotected", "position_id": 9901},
    )
    plan = {
        "position_id": 9901, "total_liability": "1", "sum_of_leg_amounts": "1",
        "execution_authorized": False, "orders_submitted": False,
        "legs": [
            {"target": "TP1", "amount": "0.5", "price": "102", "stopPrice": "98", "stopLimitPrice": "97", "close_side": "sell"},
            {"target": "TP2", "amount": "0.3", "price": "104", "stopPrice": "98", "stopLimitPrice": "97", "close_side": "sell"},
            {"target": "TP3", "amount": "0.2", "price": "106", "stopPrice": "98", "stopLimitPrice": "97", "close_side": "sell"},
        ],
    }
    first, created = persist_main_order_oco_plan(db_session, order_id=order.id, user_id=1, plan=plan)
    duplicate, created_again = persist_main_order_oco_plan(db_session, order_id=order.id, user_id=1, plan=plan)
    db_session.commit()
    assert created is True
    assert created_again is False
    assert duplicate.exit_orders_json == first.exit_orders_json

    changed = {**plan, "legs": [{**plan["legs"][0], "price": "103"}, *plan["legs"][1:]]}
    with pytest.raises(MainOrderLedgerError, match="oco_plan_immutable"):
        persist_main_order_oco_plan(db_session, order_id=order.id, user_id=1, plan=changed)


def test_oco_plan_rejects_mismatched_position_or_amounts(db_session):
    order = submit_for_reconciliation(db_session)
    record_main_order_reconciliation(
        db_session, order_id=order.id, user_id=1,
        reconciliation={"state": "position_open_unprotected", "position_id": 9901},
    )
    plan = {
        "position_id": 9902, "total_liability": "1", "sum_of_leg_amounts": "1",
        "execution_authorized": False, "orders_submitted": False,
        "legs": [
            {"target": "TP1", "amount": "0.5", "price": "102", "stopPrice": "98", "stopLimitPrice": "97", "close_side": "sell"},
            {"target": "TP2", "amount": "0.3", "price": "104", "stopPrice": "98", "stopLimitPrice": "97", "close_side": "sell"},
            {"target": "TP3", "amount": "0.2", "price": "106", "stopPrice": "98", "stopLimitPrice": "97", "close_side": "sell"},
        ],
    }
    with pytest.raises(MainOrderLedgerError, match="oco_position_id_mismatch"):
        persist_main_order_oco_plan(db_session, order_id=order.id, user_id=1, plan=plan)
    plan["position_id"] = 9901
    plan["sum_of_leg_amounts"] = "0.9"
    with pytest.raises(MainOrderLedgerError, match="oco_amounts_do_not_match_position"):
        persist_main_order_oco_plan(db_session, order_id=order.id, user_id=1, plan=plan)


def test_position_id_conflict_is_audited_and_does_not_overwrite_association(db_session):
    order = submit_for_reconciliation(db_session)
    record_main_order_reconciliation(
        db_session, order_id=order.id, user_id=1,
        reconciliation={"state": "position_open_unprotected", "position_id": 9901},
    )
    conflict = record_main_order_reconciliation(
        db_session, order_id=order.id, user_id=1,
        reconciliation={"state": "position_open_unprotected", "position_id": 9902},
    )
    db_session.commit()

    assert conflict.state == "reconciliation_required"
    assert conflict.position_id == 9901
    events = db_session.query(TradingBotMainOrderEvent).filter_by(order_id=order.id).all()
    assert events[-1].event_type == "position_reconciliation_conflict"



def prepare_persisted_oco_plan(session):
    order = submit_for_reconciliation(session)
    record_main_order_reconciliation(
        session, order_id=order.id, user_id=1,
        reconciliation={"state": "position_open_unprotected", "position_id": 9901},
    )
    plan = {
        "position_id": 9901,
        "total_liability": "1",
        "sum_of_leg_amounts": "1",
        "execution_authorized": False,
        "orders_submitted": False,
        "legs": [
            {"target": "TP1", "amount": "0.5", "price": "102", "stopPrice": "98", "stopLimitPrice": "97", "close_side": "sell"},
            {"target": "TP2", "amount": "0.3", "price": "104", "stopPrice": "98", "stopLimitPrice": "97", "close_side": "sell"},
            {"target": "TP3", "amount": "0.2", "price": "106", "stopPrice": "98", "stopLimitPrice": "97", "close_side": "sell"},
        ],
    }
    persist_main_order_oco_plan(session, order_id=order.id, user_id=1, plan=plan)
    session.commit()
    return order


def oco_pair_response(first_id, second_id, *, amount="0.5", price="102", stop_price="98", stop_limit_price="97"):
    return {
        "status": "ok",
        "orders": [
            {
                "id": first_id, "pairId": second_id, "type": "sell",
                "execution": "Limit", "price": price, "amount": amount, "status": "Active",
            },
            {
                "id": second_id, "pairId": first_id, "type": "sell",
                "execution": "StopLimit", "price": stop_limit_price,
                "param1": stop_price, "amount": amount, "status": "Inactive",
            },
        ],
    }


def test_oco_installation_failure_is_persisted_and_preserves_prior_pair_ids(db_session):
    import json

    order = prepare_persisted_oco_plan(db_session)
    recorded, _ = record_main_order_oco_pair_result(
        db_session,
        order_id=order.id,
        user_id=1,
        target="TP1",
        response=oco_pair_response(9101, 9102),
    )
    recorded_state = recorded.state
    halted = mark_main_order_oco_failure(
        db_session,
        order_id=order.id,
        user_id=1,
        target="TP2",
        blocker="oco_orderbook_stale",
    )
    db_session.commit()

    pairs = json.loads(halted.exit_orders_json)
    by_target = {item["target"]: item for item in pairs}
    assert recorded_state == "protection_installing"
    assert halted.state == "reconciliation_required"
    assert halted.last_error_code == "oco_orderbook_stale"
    assert by_target["TP1"]["state"] == "active"
    assert by_target["TP1"]["exchange_order_ids"] == [9101, 9102]
    assert by_target["TP2"]["state"] == "reconciliation_required"
    assert by_target["TP2"]["failure_code"] == "oco_orderbook_stale"
    assert by_target["TP3"]["state"] == "planned"
    event = db_session.query(TradingBotMainOrderEvent).filter_by(order_id=order.id).order_by(TradingBotMainOrderEvent.id.desc()).first()
    assert event.event_type == "oco_installation_halted"
    assert '"target":"TP2"' in event.payload_json


def test_oco_pair_result_validates_reciprocal_ids_and_activates_three_targets(db_session):
    import json

    order = prepare_persisted_oco_plan(db_session)
    for target, first_id, second_id, amount, price in (
        ("TP1", 1101, 1102, "0.5", "102"),
        ("TP2", 1201, 1202, "0.3", "104"),
        ("TP3", 1301, 1302, "0.2", "106"),
    ):
        result, recorded = record_main_order_oco_pair_result(
            db_session, order_id=order.id, user_id=1, target=target,
            response=oco_pair_response(first_id, second_id, amount=amount, price=price),
        )
        assert recorded is True
        if target != "TP3":
            assert result.state == "protection_installing"
    db_session.commit()

    assert order.state == "protection_installing"
    assert order.last_error_code == "oco_position_snapshot_required"
    pairs = json.loads(order.exit_orders_json)
    assert [pair["state"] for pair in pairs] == ["active", "active", "active"]
    assert pairs[0]["exchange_order_ids"] == [1101, 1102]
    assert pairs[0]["exchange_orders"][0]["role"] == "take_profit"
    assert pairs[0]["exchange_orders"][1]["role"] == "stop_loss"

    duplicate, recorded_again = record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP3",
        response=oco_pair_response(1301, 1302, amount="0.2", price="106"),
    )
    assert recorded_again is False
    assert duplicate.state == "protection_installing"
    assert duplicate.last_error_code == "oco_position_snapshot_required"


def test_oco_pair_result_mismatch_fails_closed_and_preserves_observed_ids(db_session):
    import json

    order = prepare_persisted_oco_plan(db_session)
    response = oco_pair_response(2101, 2102)
    response["orders"][0]["pairId"] = 9999

    result, recorded = record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP1", response=response,
    )
    db_session.commit()

    assert recorded is True
    assert result.state == "reconciliation_required"
    assert result.last_error_code == "oco_response_unresolved"
    pair = json.loads(result.exit_orders_json)[0]
    assert pair["state"] == "reconciliation_required"
    assert pair["exchange_order_ids"] == [2101, 2102]
    events = db_session.query(TradingBotMainOrderEvent).filter_by(order_id=order.id).all()
    assert events[-1].event_type == "oco_pair_reconciliation_required"


def test_oco_pair_result_conflict_never_overwrites_recorded_exchange_ids(db_session):
    import json

    order = prepare_persisted_oco_plan(db_session)
    record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP1",
        response=oco_pair_response(3101, 3102),
    )
    conflict, recorded = record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP1",
        response=oco_pair_response(4101, 4102),
    )
    db_session.commit()

    assert recorded is False
    assert conflict.state == "reconciliation_required"
    assert conflict.last_error_code == "oco_pair_result_conflict"
    pair = json.loads(conflict.exit_orders_json)[0]
    assert pair["exchange_order_ids"] == [3101, 3102]
    events = db_session.query(TradingBotMainOrderEvent).filter_by(order_id=order.id).all()
    assert events[-1].event_type == "oco_pair_result_conflict"


def test_oco_pair_result_is_user_scoped_and_rejects_unknown_target(db_session):
    order = prepare_persisted_oco_plan(db_session)
    with pytest.raises(MainOrderLedgerError, match="main_order_not_found"):
        record_main_order_oco_pair_result(
            db_session, order_id=order.id, user_id=2, target="TP1",
            response=oco_pair_response(5101, 5102),
        )
    with pytest.raises(MainOrderLedgerError, match="invalid_oco_target"):
        record_main_order_oco_pair_result(
            db_session, order_id=order.id, user_id=1, target="TP4",
            response=oco_pair_response(5101, 5102),
        )


def test_oco_pair_read_reconciliation_confirms_open_pair_and_preserves_protection_state(db_session):
    import json

    order = prepare_persisted_oco_plan(db_session)
    record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP1",
        response=oco_pair_response(6101, 6102),
    )
    snapshots = [
        {
            "id": 6101, "pairId": 6102, "type": "sell", "execution": "Limit",
            "status": "Active", "amount": "0.5", "price": "102",
        },
        {
            "id": 6102, "pairId": 6101, "type": "sell", "execution": "StopLimit",
            "status": "Inactive", "amount": "0.5", "price": "97", "param1": "98",
        },
    ]

    result, outcome = reconcile_main_order_oco_pair_snapshot(
        db_session, order_id=order.id, user_id=1, target="TP1",
        exchange_orders=snapshots,
    )
    db_session.commit()

    assert outcome == "active"
    assert result.state == "protection_installing"
    pair = json.loads(result.exit_orders_json)[0]
    assert pair["state"] == "active"
    assert {row["status"] for row in pair["exchange_orders"]} == {"active", "inactive"}


@pytest.mark.parametrize(
    ("position_snapshot_verified", "expected_state", "expected_error"),
    [
        (False, "reconciliation_required", "oco_position_snapshot_required"),
        (True, "protection_active", None),
    ],
)
def test_all_three_oco_pairs_require_verified_position_snapshot_before_protection_activation(
    db_session, position_snapshot_verified, expected_state, expected_error
):
    import json

    order = prepare_persisted_oco_plan(db_session)
    pair_specs = [
        ("TP1", 8101, 8102, "0.5", "102"),
        ("TP2", 8201, 8202, "0.3", "104"),
        ("TP3", 8301, 8302, "0.2", "106"),
    ]
    for target, first_id, second_id, amount, price in pair_specs:
        record_main_order_oco_pair_result(
            db_session, order_id=order.id, user_id=1, target=target,
            response=oco_pair_response(first_id, second_id, amount=amount, price=price),
        )
        snapshots = [
            {
                "id": first_id, "pairId": second_id, "type": "sell", "execution": "Limit",
                "status": "Active", "amount": amount, "price": price,
            },
            {
                "id": second_id, "pairId": first_id, "type": "sell", "execution": "StopLimit",
                "status": "Inactive", "amount": amount, "price": "97", "param1": "98",
            },
        ]
        result, outcome = reconcile_main_order_oco_pair_snapshot(
            db_session, order_id=order.id, user_id=1, target=target,
            exchange_orders=snapshots,
            position_snapshot_verified=(
                position_snapshot_verified if target == "TP3" else False
            ),
        )

    db_session.commit()
    assert outcome == "active"
    assert result.state == expected_state
    assert result.last_error_code == expected_error
    assert all(item["state"] == "active" for item in json.loads(result.exit_orders_json))


def test_oco_pair_read_reconciliation_marks_execution_for_position_check(db_session):
    import json

    order = prepare_persisted_oco_plan(db_session)
    record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP1",
        response=oco_pair_response(6201, 6202),
    )
    snapshots = [
        {
            "id": 6201, "pairId": 6202, "type": "sell", "execution": "Limit",
            "status": "Done", "amount": "0.5", "price": "102",
        },
        {
            "id": 6202, "pairId": 6201, "type": "sell", "execution": "StopLimit",
            "status": "Canceled", "amount": "0.5", "price": "97", "param1": "98",
        },
    ]

    result, outcome = reconcile_main_order_oco_pair_snapshot(
        db_session, order_id=order.id, user_id=1, target="TP1",
        exchange_orders=snapshots,
    )
    db_session.commit()

    assert outcome == "executed_unverified"
    assert result.state == "reconciliation_required"
    assert result.last_error_code == "oco_pair_execution_requires_position_check"
    assert json.loads(result.exit_orders_json)[0]["exchange_order_ids"] == [6201, 6202]


def test_oco_pair_read_reconciliation_rejects_missing_or_mismatched_pair_ids(db_session):
    order = prepare_persisted_oco_plan(db_session)
    record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP1",
        response=oco_pair_response(6301, 6302),
    )
    snapshots = [
        {
            "id": 6301, "pairId": 9999, "type": "sell", "execution": "Limit",
            "status": "Active", "amount": "0.5", "price": "102",
        },
        {
            "id": 6302, "pairId": 6301, "type": "sell", "execution": "StopLimit",
            "status": "Inactive", "amount": "0.5", "price": "97", "param1": "98",
        },
    ]

    result, outcome = reconcile_main_order_oco_pair_snapshot(
        db_session, order_id=order.id, user_id=1, target="TP1",
        exchange_orders=snapshots,
    )
    db_session.commit()

    assert outcome == "reconciliation_required"
    assert result.state == "reconciliation_required"
    assert result.last_error_code == "oco_snapshot_disagrees"


def test_oco_pair_read_reconciliation_requires_exact_saved_ids(db_session):
    order = prepare_persisted_oco_plan(db_session)
    record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP1",
        response=oco_pair_response(6401, 6402),
    )
    with pytest.raises(MainOrderLedgerError, match="oco_order_snapshot_ids_mismatch"):
        reconcile_main_order_oco_pair_snapshot(
            db_session, order_id=order.id, user_id=1, target="TP1",
            exchange_orders=[{
                "id": 6401, "pairId": 6402, "type": "sell", "execution": "Limit",
                "status": "Active", "amount": "0.5", "price": "102",
            }],
        )


def test_oco_pair_result_rejects_unhashable_target_and_extra_response_order(db_session):
    order = prepare_persisted_oco_plan(db_session)
    with pytest.raises(MainOrderLedgerError, match="invalid_oco_target"):
        record_main_order_oco_pair_result(
            db_session, order_id=order.id, user_id=1, target=[],
            response=oco_pair_response(6501, 6502),
        )
    response = oco_pair_response(6501, 6502)
    response["orders"].append(dict(response["orders"][0], id=6503, pairId=6501))
    result, recorded = record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP1", response=response,
    )
    assert recorded is True
    assert result.state == "reconciliation_required"


def test_oco_pair_read_reconciliation_does_not_clear_another_unresolved_pair(db_session):
    order = prepare_persisted_oco_plan(db_session)
    record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP1",
        response=oco_pair_response(6601, 6602),
    )
    record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP2",
        response={"status": "ok", "orders": []},
    )
    snapshots = [
        {
            "id": 6601, "pairId": 6602, "type": "sell", "execution": "Limit",
            "status": "Active", "amount": "0.5", "price": "102",
        },
        {
            "id": 6602, "pairId": 6601, "type": "sell", "execution": "StopLimit",
            "status": "Inactive", "amount": "0.5", "price": "97", "param1": "98",
        },
    ]

    result, outcome = reconcile_main_order_oco_pair_snapshot(
        db_session, order_id=order.id, user_id=1, target="TP1",
        exchange_orders=snapshots,
    )
    db_session.commit()

    assert outcome == "active"
    assert result.state == "reconciliation_required"
    assert result.last_error_code == "oco_other_pair_requires_reconciliation"


def test_oco_pair_read_reconciliation_does_not_accept_two_inactive_orders_as_protected(db_session):
    order = prepare_persisted_oco_plan(db_session)
    record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP1",
        response=oco_pair_response(6701, 6702),
    )
    snapshots = [
        {
            "id": 6701, "pairId": 6702, "type": "sell", "execution": "Limit",
            "status": "Inactive", "amount": "0.5", "price": "102",
        },
        {
            "id": 6702, "pairId": 6701, "type": "sell", "execution": "StopLimit",
            "status": "Inactive", "amount": "0.5", "price": "97", "param1": "98",
        },
    ]

    result, outcome = reconcile_main_order_oco_pair_snapshot(
        db_session, order_id=order.id, user_id=1, target="TP1",
        exchange_orders=snapshots,
    )
    db_session.commit()

    assert outcome == "reconciliation_required"
    assert result.state == "reconciliation_required"
    assert result.last_error_code == "oco_pair_status_unresolved"


def test_oco_pair_read_reconciliation_rejects_corrupt_persisted_decimal_values(db_session):
    import json

    order = prepare_persisted_oco_plan(db_session)
    pairs = json.loads(order.exit_orders_json)
    pairs[0]["amount"] = "NaN"
    order.exit_orders_json = json.dumps(pairs)
    db_session.commit()

    with pytest.raises(MainOrderLedgerError, match="invalid_persisted_oco_plan"):
        reconcile_main_order_oco_pair_snapshot(
            db_session, order_id=order.id, user_id=1, target="TP1",
            exchange_orders=[],
        )



@pytest.mark.parametrize(
    ("snapshot_index", "field", "value"),
    [
        (0, "pairId", 9999),
        (1, "pairId", 9998),
        (0, "type", "buy"),
        (1, "type", "buy"),
        (0, "amount", "0.4"),
        (1, "amount", "0.4"),
        (0, "price", "103"),
        (1, "price", "96"),
        (1, "param1", "99"),
    ],
)
def test_oco_read_reconciliation_rejects_asymmetric_pair_side_amount_and_price_mismatches(
    db_session, snapshot_index, field, value
):
    order = prepare_persisted_oco_plan(db_session)
    record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP1",
        response=oco_pair_response(7101, 7102),
    )
    snapshots = oco_pair_response(7101, 7102)["orders"]
    snapshots[snapshot_index][field] = value

    result, outcome = reconcile_main_order_oco_pair_snapshot(
        db_session, order_id=order.id, user_id=1, target="TP1",
        exchange_orders=snapshots,
    )
    db_session.commit()

    assert outcome == "reconciliation_required"
    assert result.state == "reconciliation_required"
    assert result.last_error_code == "oco_snapshot_disagrees"


@pytest.mark.parametrize(
    ("tp_status", "sl_status", "expected_outcome", "expected_error"),
    [
        ("Pending", "Inactive", "reconciliation_required", "oco_pair_status_unresolved"),
        ("New", "Inactive", "reconciliation_required", "oco_pair_status_unresolved"),
        ("Active", "New", "reconciliation_required", "oco_pair_status_unresolved"),
        ("Canceled", "Canceled", "cancelled_unverified", "oco_pair_cancelled_requires_position_check"),
        ("Active", "Canceled", "reconciliation_required", "oco_pair_status_unresolved"),
        ("Done", "Active", "reconciliation_required", "oco_pair_status_unresolved"),
    ],
)
def test_oco_read_reconciliation_fails_closed_on_unknown_cancelled_or_partial_statuses(
    db_session, tp_status, sl_status, expected_outcome, expected_error
):
    order = prepare_persisted_oco_plan(db_session)
    record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP1",
        response=oco_pair_response(7201, 7202),
    )
    snapshots = oco_pair_response(7201, 7202)["orders"]
    snapshots[0]["status"] = tp_status
    snapshots[1]["status"] = sl_status

    result, outcome = reconcile_main_order_oco_pair_snapshot(
        db_session, order_id=order.id, user_id=1, target="TP1",
        exchange_orders=snapshots,
    )
    db_session.commit()

    assert outcome == expected_outcome
    assert result.state == "reconciliation_required"
    assert result.last_error_code == expected_error


def test_repeated_oco_read_reconciliation_preserves_pair_ids_and_records_one_audit_event_per_attempt(db_session):
    import json
    from api.models import TradingBotMainOrderEvent

    order = prepare_persisted_oco_plan(db_session)
    record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP1",
        response=oco_pair_response(7301, 7302),
    )
    snapshots = oco_pair_response(7301, 7302)["orders"]
    before_count = db_session.query(TradingBotMainOrderEvent).filter_by(order_id=order.id).count()

    for _ in range(2):
        result, outcome = reconcile_main_order_oco_pair_snapshot(
            db_session, order_id=order.id, user_id=1, target="TP1",
            exchange_orders=snapshots,
        )
        db_session.commit()
        assert outcome == "active"
        assert result.state == "protection_installing"

    pairs = json.loads(order.exit_orders_json)
    assert pairs[0]["exchange_order_ids"] == [7301, 7302]
    assert len(pairs[0]["exchange_orders"]) == 2
    assert db_session.query(TradingBotMainOrderEvent).filter_by(
        order_id=order.id, event_type="oco_pair_reconciled"
    ).count() == 2
    after_count = db_session.query(TradingBotMainOrderEvent).filter_by(order_id=order.id).count()
    assert after_count == before_count + 2
@pytest.mark.parametrize(("tp_status", "sl_status"), [("New", "Inactive"), ("Active", "New")])
def test_oco_install_response_with_new_status_requires_reconciliation(db_session, tp_status, sl_status):
    import json

    order = prepare_persisted_oco_plan(db_session)
    response = oco_pair_response(9301, 9302)
    response["orders"][0]["status"] = tp_status
    response["orders"][1]["status"] = sl_status

    recorded, changed = record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP1", response=response,
    )
    db_session.commit()

    pairs = json.loads(recorded.exit_orders_json)
    tp1 = next(item for item in pairs if item["target"] == "TP1")
    assert changed is True
    assert recorded.state == "reconciliation_required"
    assert recorded.last_error_code == "oco_response_unresolved"
    assert tp1["state"] == "reconciliation_required"
    assert tp1["exchange_order_ids"] == [9301, 9302]
    assert {item["status"] for item in tp1["exchange_orders"]} == {tp_status.lower(), sl_status.lower()}


def test_oco_cancel_intent_is_durable_idempotent_and_blocks_protection_claim(db_session):
    import json

    order = prepare_persisted_oco_plan(db_session)
    record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP1",
        response=oco_pair_response(9401, 9402),
    )
    recorded, created = request_main_order_oco_pair_cancel(
        db_session, order_id=order.id, user_id=1, target="TP1",
        cancellation_key="cancel-key-tp1-0001",
    )
    duplicate, created_again = request_main_order_oco_pair_cancel(
        db_session, order_id=order.id, user_id=1, target="TP1",
        cancellation_key="cancel-key-tp1-0001",
    )
    db_session.commit()

    pair = json.loads(recorded.exit_orders_json)[0]
    assert created is True
    assert created_again is False
    assert duplicate.id == order.id
    assert recorded.state == "reconciliation_required"
    assert recorded.last_error_code == "oco_cancel_pending_reconciliation"
    assert pair["state"] == "cancel_requested"
    assert pair["cancel_request"]["order_ids"] == [9401, 9402]
    assert pair["cancel_request"]["state"] == "pending_exchange_result"
    assert db_session.query(TradingBotMainOrderEvent).filter_by(
        order_id=order.id, event_type="oco_pair_cancel_requested"
    ).count() == 1


def test_oco_cancel_intent_rejects_different_retry_key_and_wrong_user(db_session):
    order = prepare_persisted_oco_plan(db_session)
    record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP1",
        response=oco_pair_response(9501, 9502),
    )
    request_main_order_oco_pair_cancel(
        db_session, order_id=order.id, user_id=1, target="TP1",
        cancellation_key="cancel-key-tp1-0002",
    )

    with pytest.raises(MainOrderLedgerError, match="oco_cancellation_already_requested"):
        request_main_order_oco_pair_cancel(
            db_session, order_id=order.id, user_id=1, target="TP1",
            cancellation_key="cancel-key-tp1-0003",
        )
    with pytest.raises(MainOrderLedgerError, match="main_order_not_found"):
        request_main_order_oco_pair_cancel(
            db_session, order_id=order.id, user_id=2, target="TP1",
            cancellation_key="cancel-key-tp1-0004",
        )


def test_oco_cancel_intent_requires_confirmed_pair_and_exact_ids(db_session):
    order = prepare_persisted_oco_plan(db_session)
    with pytest.raises(MainOrderLedgerError, match="main_order_not_ready_for_oco_cancellation"):
        request_main_order_oco_pair_cancel(
            db_session, order_id=order.id, user_id=1, target="TP1",
            cancellation_key="cancel-key-tp1-0005",
        )

    record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP1",
        response=oco_pair_response(9601, 9602),
    )
    import json
    pairs = json.loads(order.exit_orders_json)
    pairs[0]["exchange_order_ids"] = [9601, 9601]
    order.exit_orders_json = json.dumps(pairs)
    db_session.commit()

    with pytest.raises(MainOrderLedgerError, match="oco_pair_ids_unavailable"):
        request_main_order_oco_pair_cancel(
            db_session, order_id=order.id, user_id=1, target="TP1",
            cancellation_key="cancel-key-tp1-0006",
        )


def test_oco_reconciliation_preserves_cancel_intent_until_exchange_and_position_verified(db_session):
    import json

    order = prepare_persisted_oco_plan(db_session)
    record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP1",
        response=oco_pair_response(9701, 9702),
    )
    request_main_order_oco_pair_cancel(
        db_session, order_id=order.id, user_id=1, target="TP1",
        cancellation_key="cancel-key-tp1-0007",
    )
    active_snapshots = [
        {"id": 9701, "pairId": 9702, "type": "sell", "execution": "Limit",
         "status": "Active", "amount": "0.5", "price": "102"},
        {"id": 9702, "pairId": 9701, "type": "sell", "execution": "StopLimit",
         "status": "Inactive", "amount": "0.5", "price": "97", "param1": "98"},
    ]

    result, outcome = reconcile_main_order_oco_pair_snapshot(
        db_session, order_id=order.id, user_id=1, target="TP1",
        exchange_orders=active_snapshots, position_snapshot_verified=True,
    )
    pair = json.loads(result.exit_orders_json)[0]
    assert outcome == "still_open_after_cancel_request"
    assert result.state == "reconciliation_required"
    assert result.last_error_code == "oco_cancel_not_confirmed"
    assert pair["cancel_request"]["key"] == "cancel-key-tp1-0007"
    assert pair["cancel_request"]["state"] == "still_open_after_cancel_request"

    canceled_snapshots = [dict(row, status="Canceled") for row in active_snapshots]
    result, outcome = reconcile_main_order_oco_pair_snapshot(
        db_session, order_id=order.id, user_id=1, target="TP1",
        exchange_orders=canceled_snapshots, position_snapshot_verified=False,
    )
    pair = json.loads(result.exit_orders_json)[0]
    assert outcome == "exchange_confirmed_canceled_unverified"
    assert result.state == "reconciliation_required"
    assert result.last_error_code == "oco_pair_cancelled_requires_position_check"
    assert pair["cancel_request"]["state"] == "exchange_confirmed_canceled_unverified"
    assert pair["cancel_request"]["key"] == "cancel-key-tp1-0007"



@pytest.mark.parametrize(
    ("tp_status", "sl_status", "expected_outcome", "expected_cancel_state", "expected_error"),
    [
        (
            "Done", "Canceled", "execution_requires_position_check",
            "execution_requires_position_check", "oco_pair_execution_requires_position_check",
        ),
        (
            "Pending", "Active", "reconciliation_required",
            "unresolved", "oco_cancel_status_unresolved",
        ),
    ],
)
def test_oco_cancel_intent_fails_closed_on_executed_or_unknown_exchange_status(
    db_session, tp_status, sl_status, expected_outcome, expected_cancel_state, expected_error,
):
    import json

    order = prepare_persisted_oco_plan(db_session)
    record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP1",
        response=oco_pair_response(9801, 9802),
    )
    request_main_order_oco_pair_cancel(
        db_session, order_id=order.id, user_id=1, target="TP1",
        cancellation_key="cancel-key-tp1-edge-0008",
    )
    snapshots = oco_pair_response(9801, 9802)["orders"]
    snapshots[0]["status"] = tp_status
    snapshots[1]["status"] = sl_status

    result, outcome = reconcile_main_order_oco_pair_snapshot(
        db_session, order_id=order.id, user_id=1, target="TP1",
        exchange_orders=snapshots, position_snapshot_verified=False,
    )
    db_session.commit()

    pair = next(
        item for item in json.loads(result.exit_orders_json)
        if item["target"] == "TP1"
    )
    assert outcome == expected_outcome
    assert result.state == "reconciliation_required"
    assert result.last_error_code == expected_error
    assert pair["cancel_request"]["key"] == "cancel-key-tp1-edge-0008"
    assert pair["cancel_request"]["state"] == expected_cancel_state

def test_active_pair_reconciliation_cannot_downgrade_unresolved_cancelled_pair(db_session):
    import json

    order = prepare_persisted_oco_plan(db_session)
    record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP1",
        response=oco_pair_response(9801, 9802),
    )
    record_main_order_oco_pair_result(
        db_session, order_id=order.id, user_id=1, target="TP2",
        response=oco_pair_response(
            9811, 9812, amount="0.3", price="104",
        ),
    )
    request_main_order_oco_pair_cancel(
        db_session, order_id=order.id, user_id=1, target="TP1",
        cancellation_key="cancel-key-parent-gate-01",
    )

    canceled_tp1 = [
        {"id": 9801, "pairId": 9802, "type": "sell", "execution": "Limit",
         "status": "Canceled", "amount": "0.5", "price": "102"},
        {"id": 9802, "pairId": 9801, "type": "sell", "execution": "StopLimit",
         "status": "Canceled", "amount": "0.5", "price": "97", "param1": "98"},
    ]
    result, outcome = reconcile_main_order_oco_pair_snapshot(
        db_session, order_id=order.id, user_id=1, target="TP1",
        exchange_orders=canceled_tp1, position_snapshot_verified=False,
    )
    assert outcome == "exchange_confirmed_canceled_unverified"
    assert result.state == "reconciliation_required"

    active_tp2 = [
        {"id": 9811, "pairId": 9812, "type": "sell", "execution": "Limit",
         "status": "Active", "amount": "0.3", "price": "104"},
        {"id": 9812, "pairId": 9811, "type": "sell", "execution": "StopLimit",
         "status": "Inactive", "amount": "0.3", "price": "97", "param1": "98"},
    ]
    result, outcome = reconcile_main_order_oco_pair_snapshot(
        db_session, order_id=order.id, user_id=1, target="TP2",
        exchange_orders=active_tp2, position_snapshot_verified=True,
    )

    pairs = {item["target"]: item for item in json.loads(result.exit_orders_json)}
    assert outcome == "active"
    assert pairs["TP2"]["state"] == "active"
    assert pairs["TP1"]["state"] == "exchange_confirmed_canceled_unverified"
    assert pairs["TP1"]["cancel_request"]["state"] == "exchange_confirmed_canceled_unverified"
    assert result.state == "reconciliation_required"
    assert result.last_error_code == "oco_other_pair_requires_reconciliation"

