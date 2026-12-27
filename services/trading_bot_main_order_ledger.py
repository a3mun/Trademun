"""Durable, user-scoped state transitions for future manual main-account orders.

This module never talks to Nobitex. It only persists a prepared order and
atomically claims a one-time confirmation when every execution gate is true.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from api.models import TradingBotMainOrder, TradingBotMainOrderEvent


class MainOrderLedgerError(RuntimeError):
    """Stable, non-sensitive error code for order-ledger operations."""


PENDING = "awaiting_confirmation"
SUBMITTING = "submitting"
SUBMISSION_UNKNOWN = "submission_unknown"
SUBMITTED = "submitted"
REJECTED = "rejected"


def hash_confirmation_token(token: str) -> str:
    value = str(token or "")
    if not 32 <= len(value) <= 256:
        raise MainOrderLedgerError("invalid_confirmation_token")
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _now(value: datetime | None = None) -> datetime:
    current = value or datetime.now(timezone.utc)
    if current.tzinfo is None:
        return current.replace(tzinfo=timezone.utc)
    return current.astimezone(timezone.utc)


def _json_object(value: Any, error_code: str) -> str:
    if not isinstance(value, dict):
        raise MainOrderLedgerError(error_code)
    try:
        return json.dumps(value, ensure_ascii=True, separators=(",", ":"), sort_keys=True, allow_nan=False)
    except (TypeError, ValueError):
        raise MainOrderLedgerError(error_code) from None


def _append_event(
    session: Session,
    *,
    order: TradingBotMainOrder,
    event_type: str,
    payload: dict[str, Any] | None = None,
    now: datetime,
) -> None:
    session.add(TradingBotMainOrderEvent(
        order_id=order.id,
        user_id=order.user_id,
        event_type=event_type,
        payload_json=_json_object(payload or {}, "invalid_order_event_payload"),
        created_at=now,
    ))


def create_pending_main_order(
    session: Session,
    *,
    user_id: int,
    idempotency_key: str,
    client_reference: str,
    market_symbol: str,
    timeframe: str,
    direction: str,
    leverage: str,
    request_payload: dict[str, Any],
    confirmation_token: str,
    expires_at: datetime,
    now: datetime | None = None,
) -> tuple[TradingBotMainOrder, bool]:
    """Persist one prepared order; repeated identical idempotency keys are safe."""
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        raise MainOrderLedgerError("invalid_user")
    if not re.fullmatch(r"[A-Za-z0-9._:-]{8,128}", str(idempotency_key or "")):
        raise MainOrderLedgerError("invalid_idempotency_key")
    if not re.fullmatch(r"[A-Za-z0-9._:-]{8,64}", str(client_reference or "")):
        raise MainOrderLedgerError("invalid_client_reference")
    symbol = str(market_symbol or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{5,24}", symbol):
        raise MainOrderLedgerError("invalid_market_symbol")
    if not isinstance(timeframe, str) or not 1 <= len(timeframe) <= 32:
        raise MainOrderLedgerError("invalid_timeframe")
    side = str(direction or "").strip().lower()
    if side not in {"long", "short"}:
        raise MainOrderLedgerError("invalid_direction")
    try:
        leverage_value = str(leverage)
        if not re.fullmatch(r"(?:[1-9](?:\.5)?|10)", leverage_value):
            raise ValueError
    except (TypeError, ValueError):
        raise MainOrderLedgerError("invalid_leverage") from None
    expires = _now(expires_at)
    current = _now(now)
    if expires <= current:
        raise MainOrderLedgerError("confirmation_expiry_invalid")
    payload_json = _json_object(request_payload, "invalid_order_request")
    token_hash = hash_confirmation_token(confirmation_token)

    existing = session.exec(
        select(TradingBotMainOrder)
        .where(
            TradingBotMainOrder.user_id == user_id,
            TradingBotMainOrder.idempotency_key == idempotency_key,
        )
        .with_for_update()
    ).first()
    if existing is not None:
        if (
            existing.request_json != payload_json
            or existing.client_reference != client_reference
            or existing.state != PENDING
        ):
            raise MainOrderLedgerError("idempotency_conflict")
        return existing, False

    order = TradingBotMainOrder(
        user_id=user_id,
        idempotency_key=idempotency_key,
        client_reference=client_reference,
        market_symbol=symbol,
        timeframe=timeframe,
        direction=side,
        leverage=leverage_value,
        state=PENDING,
        request_json=payload_json,
        confirmation_hash=token_hash,
        confirmation_expires_at=expires,
        created_at=current,
        updated_at=current,
    )
    try:
        session.add(order)
        session.flush()
    except IntegrityError:
        session.rollback()
        raise MainOrderLedgerError("order_reference_conflict") from None
    _append_event(
        session,
        order=order,
        event_type="confirmation_prepared",
        payload={"market_symbol": symbol, "timeframe": timeframe, "direction": side},
        now=current,
    )
    session.flush()
    return order, True



def create_review_draft_main_order(
    session: Session,
    *,
    user_id: int,
    idempotency_key: str,
    client_reference: str,
    market_symbol: str,
    timeframe: str,
    direction: str,
    leverage: str,
    review_payload: dict[str, Any],
    now: datetime | None = None,
) -> tuple[TradingBotMainOrder, bool]:
    """Persist a read-only risk review; it has no confirmation token or execution path."""
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        raise MainOrderLedgerError("invalid_user")
    if not re.fullmatch(r"[A-Za-z0-9._:-]{8,128}", str(idempotency_key or "")):
        raise MainOrderLedgerError("invalid_idempotency_key")
    if not re.fullmatch(r"[A-Za-z0-9._:-]{8,64}", str(client_reference or "")):
        raise MainOrderLedgerError("invalid_client_reference")
    symbol = str(market_symbol or "").strip().upper()
    if not re.fullmatch(r"[A-Z0-9]{5,24}", symbol):
        raise MainOrderLedgerError("invalid_market_symbol")
    if not isinstance(timeframe, str) or not 1 <= len(timeframe) <= 32:
        raise MainOrderLedgerError("invalid_timeframe")
    side = str(direction or "").strip().lower()
    if side not in {"long", "short"}:
        raise MainOrderLedgerError("invalid_direction")
    leverage_value = str(leverage)
    if not re.fullmatch(r"(?:[1-9](?:\.5)?|10)", leverage_value):
        raise MainOrderLedgerError("invalid_leverage")
    payload_json = _json_object(review_payload, "invalid_order_review")
    current = _now(now)

    existing = session.exec(
        select(TradingBotMainOrder)
        .where(
            TradingBotMainOrder.user_id == user_id,
            TradingBotMainOrder.idempotency_key == idempotency_key,
        )
        .with_for_update()
    ).first()
    if existing is not None:
        if (
            existing.state != "review_required"
            or existing.market_symbol != symbol
            or existing.timeframe != timeframe
            or existing.direction != side
            or existing.leverage != leverage_value
        ):
            raise MainOrderLedgerError("idempotency_conflict")
        # The same client request key always resolves to the original snapshot,
        # even if market data changed while the caller was retrying.
        return existing, False

    order = TradingBotMainOrder(
        user_id=user_id,
        idempotency_key=idempotency_key,
        client_reference=client_reference,
        market_symbol=symbol,
        timeframe=timeframe,
        direction=side,
        leverage=leverage_value,
        state="review_required",
        request_json=payload_json,
        confirmation_hash=None,
        confirmation_expires_at=None,
        created_at=current,
        updated_at=current,
    )
    try:
        session.add(order)
        session.flush()
    except IntegrityError:
        session.rollback()
        raise MainOrderLedgerError("order_reference_conflict") from None
    _append_event(
        session,
        order=order,
        event_type="risk_review_prepared",
        payload={"market_symbol": symbol, "timeframe": timeframe, "direction": side},
        now=current,
    )
    session.flush()
    return order, True


def get_user_main_order(
    session: Session, *, order_id: int, user_id: int
) -> TradingBotMainOrder | None:
    """Read one ledger record only when it belongs to the authenticated user."""
    if isinstance(order_id, bool) or not isinstance(order_id, int) or order_id <= 0:
        raise MainOrderLedgerError("invalid_order_id")
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        raise MainOrderLedgerError("invalid_user")
    return session.exec(
        select(TradingBotMainOrder).where(
            TradingBotMainOrder.id == order_id,
            TradingBotMainOrder.user_id == user_id,
        )
    ).first()

def claim_main_order_submission(
    session: Session,
    *,
    order_id: int,
    user_id: int,
    confirmation_token: str,
    manual_approval_required: bool,
    live_orders_enabled: bool,
    execution_authorized: bool,
    now: datetime | None = None,
) -> TradingBotMainOrder:
    """Atomically consume a one-time confirmation; never performs an exchange call."""
    if not (manual_approval_required is True and live_orders_enabled is True and execution_authorized is True):
        raise MainOrderLedgerError("main_execution_locked")
    if isinstance(order_id, bool) or not isinstance(order_id, int) or order_id <= 0:
        raise MainOrderLedgerError("invalid_order_id")
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        raise MainOrderLedgerError("invalid_user")
    order = session.exec(
        select(TradingBotMainOrder)
        .where(TradingBotMainOrder.id == order_id, TradingBotMainOrder.user_id == user_id)
        .with_for_update()
    ).first()
    if order is None:
        raise MainOrderLedgerError("main_order_not_found")
    if order.state != PENDING:
        raise MainOrderLedgerError("main_order_not_confirmable")
    current = _now(now)
    expiry = _now(order.confirmation_expires_at) if order.confirmation_expires_at else None
    if expiry is None or expiry <= current:
        raise MainOrderLedgerError("confirmation_expired")
    supplied_hash = hash_confirmation_token(confirmation_token)
    if not order.confirmation_hash or not hmac.compare_digest(order.confirmation_hash, supplied_hash):
        raise MainOrderLedgerError("confirmation_token_invalid")

    order.state = SUBMITTING
    order.confirmation_hash = None
    order.submitted_at = current
    order.updated_at = current
    _append_event(session, order=order, event_type="submission_claimed", now=current)
    session.flush()
    return order



def record_main_order_reconciliation(
    session: Session,
    *,
    order_id: int,
    user_id: int,
    reconciliation: dict[str, Any],
    now: datetime | None = None,
) -> TradingBotMainOrder:
    """Persist a read-only exchange reconciliation result; never places protection orders."""
    if not isinstance(reconciliation, dict):
        raise MainOrderLedgerError("invalid_reconciliation_result")
    if isinstance(order_id, bool) or not isinstance(order_id, int) or order_id <= 0:
        raise MainOrderLedgerError("invalid_order_id")
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        raise MainOrderLedgerError("invalid_user")
    state = str(reconciliation.get("state") or "")
    allowed_states = {
        "awaiting_fill",
        "entry_order_remainder_open",
        "order_status_unresolved",
        "order_timestamp_mismatch",
        "position_not_found",
        "position_not_yet_visible",
        "position_match_ambiguous",
        "position_open_unprotected",
        "position_closed_pre_protection",
        "position_status_unresolved",
    }
    if state not in allowed_states:
        raise MainOrderLedgerError("invalid_reconciliation_state")
    current = _now(now)
    order = session.exec(
        select(TradingBotMainOrder)
        .where(TradingBotMainOrder.id == order_id, TradingBotMainOrder.user_id == user_id)
        .with_for_update()
    ).first()
    if order is None:
        raise MainOrderLedgerError("main_order_not_found")
    if order.state not in {SUBMITTED, "entry_order_remainder_open", "position_open_unprotected", "position_closed_pre_protection", "reconciliation_required"}:
        raise MainOrderLedgerError("main_order_not_reconcilable")
    if order.entry_order_id is None or order.entry_order_id <= 0:
        raise MainOrderLedgerError("entry_order_id_unavailable")

    position_id = reconciliation.get("position_id")
    stale_snapshot_states = {
        "awaiting_fill",
        "entry_order_remainder_open",
        "order_status_unresolved",
        "position_not_found",
        "position_not_yet_visible",
    }
    if order.position_id is not None and state in stale_snapshot_states:
        # Once an exchange position has been associated, an incomplete or
        # contradictory later snapshot must never erase that association or
        # make the order look like an ordinary submitted entry again.
        order.state = "reconciliation_required"
        order.last_error_code = "position_snapshot_disagrees"
        order.updated_at = current
        order.last_reconciled_at = current
        _append_event(
            session,
            order=order,
            event_type="position_snapshot_disagreement",
            payload={"observed_state": state, "retained_position_id": order.position_id},
            now=current,
        )
        session.flush()
        return order

    if state in {"position_open_unprotected", "position_closed_pre_protection", "position_status_unresolved"}:
        if isinstance(position_id, bool) or not isinstance(position_id, int) or position_id <= 0:
            raise MainOrderLedgerError("invalid_exchange_position_id")
        if order.position_id is not None and order.position_id != position_id:
            order.state = "reconciliation_required"
            order.last_error_code = "position_id_conflict"
            order.updated_at = current
            order.last_reconciled_at = current
            _append_event(
                session, order=order, event_type="position_reconciliation_conflict",
                payload={"existing_position_id": order.position_id, "observed_position_id": position_id},
                now=current,
            )
            session.flush()
            return order
        order.position_id = position_id

    if state in {"position_open_unprotected", "position_closed_pre_protection"}:
        order.state = state
        order.last_error_code = None
    elif state == "entry_order_remainder_open":
        order.state = state
        order.last_error_code = state
    elif state in {"position_match_ambiguous", "position_status_unresolved", "order_timestamp_mismatch"}:
        order.state = "reconciliation_required"
        order.last_error_code = state
    else:
        order.state = SUBMITTED
        order.last_error_code = None
    order.last_reconciled_at = current
    order.updated_at = current
    safe_payload = {
        key: reconciliation.get(key)
        for key in ("state", "position_id", "matched_amount", "remaining_amount", "order_status", "position_status", "candidate_count")
        if reconciliation.get(key) is not None
    }
    _append_event(
        session, order=order, event_type="position_reconciliation",
        payload=safe_payload, now=current,
    )
    session.flush()
    return order


def persist_main_order_oco_plan(
    session: Session,
    *,
    order_id: int,
    user_id: int,
    plan: dict[str, Any],
    now: datetime | None = None,
) -> tuple[TradingBotMainOrder, bool]:
    """Persist a validated three-pair OCO plan without submitting exchange orders."""
    if not isinstance(plan, dict):
        raise MainOrderLedgerError("invalid_oco_plan")
    if plan.get("execution_authorized") is not False or plan.get("orders_submitted") is not False:
        raise MainOrderLedgerError("oco_plan_must_be_non_executable")
    if isinstance(order_id, bool) or not isinstance(order_id, int) or order_id <= 0:
        raise MainOrderLedgerError("invalid_order_id")
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        raise MainOrderLedgerError("invalid_user")

    order = session.exec(
        select(TradingBotMainOrder)
        .where(TradingBotMainOrder.id == order_id, TradingBotMainOrder.user_id == user_id)
        .with_for_update()
    ).first()
    if order is None:
        raise MainOrderLedgerError("main_order_not_found")
    if order.state not in {"position_open_unprotected", "protection_planned"}:
        raise MainOrderLedgerError("main_order_not_ready_for_oco_plan")
    if order.position_id is None or plan.get("position_id") != order.position_id:
        raise MainOrderLedgerError("oco_position_id_mismatch")

    raw_legs = plan.get("legs")
    if not isinstance(raw_legs, list) or len(raw_legs) != 3:
        raise MainOrderLedgerError("three_oco_pairs_required")
    expected_close_side = "sell" if order.direction == "long" else "buy"
    targets = ("TP1", "TP2", "TP3")
    pairs: list[dict[str, Any]] = []
    amounts: list[Decimal] = []
    for expected_target, raw_leg in zip(targets, raw_legs):
        if not isinstance(raw_leg, dict) or raw_leg.get("target") != expected_target:
            raise MainOrderLedgerError("oco_pair_order_invalid")
        if raw_leg.get("close_side") != expected_close_side:
            raise MainOrderLedgerError("oco_close_side_mismatch")
        normalized: dict[str, str] = {}
        for field, error_code in (
            ("amount", "invalid_oco_amount"),
            ("price", "invalid_oco_take_profit_price"),
            ("stopPrice", "invalid_oco_stop_price"),
            ("stopLimitPrice", "invalid_oco_stop_limit_price"),
        ):
            raw_value = raw_leg.get(field)
            if isinstance(raw_value, bool) or raw_value is None:
                raise MainOrderLedgerError(error_code)
            try:
                numeric = Decimal(str(raw_value))
            except (InvalidOperation, TypeError, ValueError):
                raise MainOrderLedgerError(error_code) from None
            if not numeric.is_finite() or numeric <= 0:
                raise MainOrderLedgerError(error_code)
            normalized[field] = format(numeric, "f")
        amounts.append(Decimal(normalized["amount"]))
        pairs.append({
            "target": expected_target,
            "amount": normalized["amount"],
            "take_profit_price": normalized["price"],
            "stop_price": normalized["stopPrice"],
            "stop_limit_price": normalized["stopLimitPrice"],
            "close_side": expected_close_side,
            "state": "planned",
            "exchange_order_ids": [],
        })

    try:
        total = Decimal(str(plan.get("total_liability")))
        amount_sum = Decimal(str(plan.get("sum_of_leg_amounts")))
    except (InvalidOperation, TypeError, ValueError):
        raise MainOrderLedgerError("invalid_oco_total_amount") from None
    if (
        not total.is_finite() or total <= 0
        or not amount_sum.is_finite() or amount_sum != total
        or sum(amounts, Decimal("0")) != total
    ):
        raise MainOrderLedgerError("oco_amounts_do_not_match_position")

    serialized = json.dumps(pairs, ensure_ascii=True, separators=(",", ":"), sort_keys=True, allow_nan=False)
    if order.state == "protection_planned":
        if order.exit_orders_json != serialized:
            raise MainOrderLedgerError("oco_plan_immutable")
        return order, False
    if order.exit_orders_json not in {"", "[]", None}:
        raise MainOrderLedgerError("oco_plan_already_exists")

    current = _now(now)
    order.exit_orders_json = serialized
    order.state = "protection_planned"
    order.last_error_code = None
    order.updated_at = current
    _append_event(
        session,
        order=order,
        event_type="oco_plan_persisted",
        payload={"position_id": order.position_id, "targets": list(targets), "pair_count": 3},
        now=current,
    )
    session.flush()
    return order, True



def record_main_order_oco_pair_result(
    session: Session,
    *,
    order_id: int,
    user_id: int,
    target: str,
    response: dict[str, Any],
    now: datetime | None = None,
) -> tuple[TradingBotMainOrder, bool]:
    """Record one returned OCO pair; malformed/ambiguous responses fail closed."""
    if isinstance(order_id, bool) or not isinstance(order_id, int) or order_id <= 0:
        raise MainOrderLedgerError("invalid_order_id")
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        raise MainOrderLedgerError("invalid_user")
    if not isinstance(target, str) or target not in {"TP1", "TP2", "TP3"}:
        raise MainOrderLedgerError("invalid_oco_target")

    order = session.exec(
        select(TradingBotMainOrder)
        .where(TradingBotMainOrder.id == order_id, TradingBotMainOrder.user_id == user_id)
        .with_for_update()
    ).first()
    if order is None:
        raise MainOrderLedgerError("main_order_not_found")
    if order.state not in {"protection_planned", "protection_installing", "protection_active"}:
        raise MainOrderLedgerError("main_order_not_ready_for_oco_result")
    if order.position_id is None:
        raise MainOrderLedgerError("oco_position_id_unavailable")
    try:
        pairs = json.loads(order.exit_orders_json or "[]")
    except (TypeError, ValueError):
        raise MainOrderLedgerError("invalid_persisted_oco_plan") from None
    if not isinstance(pairs, list) or len(pairs) != 3:
        raise MainOrderLedgerError("invalid_persisted_oco_plan")
    pair = next((item for item in pairs if isinstance(item, dict) and item.get("target") == target), None)
    if pair is None:
        raise MainOrderLedgerError("oco_target_not_found")

    def positive_id(value: Any) -> int | None:
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value if value > 0 else None
        if isinstance(value, str) and re.fullmatch(r"[0-9]{1,18}", value):
            parsed = int(value)
            return parsed if parsed > 0 else None
        return None

    expected_side = "sell" if order.direction == "long" else "buy"
    try:
        expected_amount = Decimal(str(pair.get("amount")))
        expected_tp = Decimal(str(pair.get("take_profit_price")))
        expected_stop = Decimal(str(pair.get("stop_price")))
        expected_stop_limit = Decimal(str(pair.get("stop_limit_price")))
    except (InvalidOperation, TypeError, ValueError):
        raise MainOrderLedgerError("invalid_persisted_oco_plan") from None
    if any(not value.is_finite() or value <= 0 for value in (expected_amount, expected_tp, expected_stop, expected_stop_limit)):
        raise MainOrderLedgerError("invalid_persisted_oco_plan")

    expected_ids: set[int] = set()
    saved_ids = pair.get("exchange_order_ids")
    if isinstance(saved_ids, list):
        expected_ids.update(value for raw in saved_ids if (value := positive_id(raw)) is not None)
    saved_rows = pair.get("exchange_orders")
    if isinstance(saved_rows, list):
        for saved in saved_rows:
            if not isinstance(saved, dict):
                continue
            for field in ("id", "pair_id"):
                value = positive_id(saved.get(field))
                if value is not None:
                    expected_ids.add(value)
    if len(expected_ids) != 2:
        raise MainOrderLedgerError("oco_pair_ids_unavailable")

    indexed: dict[int, dict[str, Any]] = {}
    for raw in exchange_orders:
        exchange_id = positive_id(raw.get("id"))
        if exchange_id is None or exchange_id in indexed:
            raise MainOrderLedgerError("invalid_oco_order_snapshot")
        indexed[exchange_id] = raw
    if set(indexed) != expected_ids:
        raise MainOrderLedgerError("oco_order_snapshot_ids_mismatch")

    normalized: dict[str, dict[str, Any]] = {}
    malformed = False
    for exchange_id, raw in indexed.items():
        pair_id = positive_id(raw.get("pairId"))
        execution = str(raw.get("execution") or "").strip().lower()
        side = str(raw.get("type") or "").strip().lower()
        status_value = str(raw.get("status") or "").strip().lower()
        try:
            amount = Decimal(str(raw.get("amount")))
            price = Decimal(str(raw.get("price")))
            param1 = Decimal(str(raw.get("param1"))) if raw.get("param1") is not None else None
        except (InvalidOperation, TypeError, ValueError):
            malformed = True
            continue
        if not amount.is_finite() or not price.is_finite() or (param1 is not None and not param1.is_finite()):
            malformed = True
            continue
        normalized[exchange_id] = {
            "id": exchange_id, "pair_id": pair_id, "execution": execution,
            "side": side, "status": status_value, "amount": amount,
            "price": price, "param1": param1,
        }

    limit_rows = [item for item in normalized.values() if item["execution"] == "limit"]
    stop_rows = [item for item in normalized.values() if item["execution"] == "stoplimit"]
    valid = (
        not malformed
        and len(normalized) == 2
        and len(limit_rows) == 1
        and len(stop_rows) == 1
    )
    if valid:
        tp, sl = limit_rows[0], stop_rows[0]
        valid = (
            tp["pair_id"] == sl["id"]
            and sl["pair_id"] == tp["id"]
            and tp["side"] == expected_side
            and sl["side"] == expected_side
            and tp["amount"] == expected_amount
            and sl["amount"] == expected_amount
            and tp["price"] == expected_tp
            and sl["price"] == expected_stop_limit
            and sl["param1"] == expected_stop
        )
    else:
        tp = sl = None

    if not valid:
        outcome = "reconciliation_required"
        parent_state = "reconciliation_required"
        error_code = "oco_snapshot_disagrees"
    else:
        statuses = {tp["status"], sl["status"]}
        open_statuses = {"active", "inactive", "new"}
        if statuses.issubset(open_statuses) and ({"active", "new"} & statuses):
            outcome = "active"
            all_pairs_active = all(
                isinstance(item, dict) and item.get("state") == "active"
                for item in pairs
            )
            other_pair_unresolved = any(
                isinstance(item, dict)
                and item.get("target") != target
                and item.get("state") in {"reconciliation_required", "executed_unverified", "cancelled_unverified"}
                for item in pairs
            )
            if other_pair_unresolved:
                parent_state = "reconciliation_required"
                error_code = "oco_other_pair_requires_reconciliation"
            else:
                parent_state = "protection_active" if all_pairs_active else "protection_installing"
                error_code = None
        elif (
            tp["status"] == "done" and sl["status"] == "canceled"
        ) or (
            sl["status"] == "done" and tp["status"] == "canceled"
        ):
            outcome = "executed_unverified"
            parent_state = "reconciliation_required"
            error_code = "oco_pair_execution_requires_position_check"
        elif statuses == {"canceled"}:
            outcome = "cancelled_unverified"
            parent_state = "reconciliation_required"
            error_code = "oco_pair_cancelled_requires_position_check"
        else:
            outcome = "reconciliation_required"
            parent_state = "reconciliation_required"
            error_code = "oco_pair_status_unresolved"

    current = _now(now)
    pair["state"] = outcome
    pair["exchange_orders"] = [
        {
            "role": "take_profit" if item["execution"] == "limit" else "stop_loss",
            "id": item["id"],
            "pair_id": item["pair_id"],
            "execution": item["execution"],
            "status": item["status"],
        }
        for item in normalized.values()
    ]
    order.state = parent_state
    order.last_error_code = error_code
    order.last_reconciled_at = current
    order.updated_at = current
    order.exit_orders_json = json.dumps(pairs, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
    _append_event(
        session, order=order, event_type="oco_pair_reconciled",
        payload={"target": target, "outcome": outcome, "order_ids": sorted(expected_ids)},
        now=current,
    )
    session.flush()
    return order, outcome


def mark_main_order_submission_unknown(
    session: Session, *, order_id: int, user_id: int, error_code: str, now: datetime | None = None
) -> TradingBotMainOrder:
    return _transition(
        session, order_id=order_id, user_id=user_id, expected={SUBMITTING},
        target=SUBMISSION_UNKNOWN, event_type="submission_unknown",
        error_code=error_code, now=now,
    )


def mark_main_order_submitted(
    session: Session, *, order_id: int, user_id: int, entry_order_id: int,
    response_payload: dict[str, Any], now: datetime | None = None,
) -> TradingBotMainOrder:
    if isinstance(entry_order_id, bool) or not isinstance(entry_order_id, int) or entry_order_id <= 0:
        raise MainOrderLedgerError("invalid_exchange_order_id")
    if not isinstance(response_payload, dict):
        raise MainOrderLedgerError("invalid_exchange_response")
    raw_status = str(response_payload.get("status") or "ok").strip().lower()
    response_status = raw_status if raw_status in {"ok", "success", "failed"} else "unknown"
    safe_response = _json_object(
        {"status": response_status, "order_id": entry_order_id},
        "invalid_exchange_response",
    )
    order = _transition(
        session, order_id=order_id, user_id=user_id, expected={SUBMITTING},
        target=SUBMITTED, event_type="entry_order_submitted", now=now,
    )
    order.entry_order_id = entry_order_id
    order.response_json = safe_response
    session.flush()
    return order


def _transition(
    session: Session, *, order_id: int, user_id: int, expected: set[str],
    target: str, event_type: str, error_code: str | None = None,
    now: datetime | None = None,
) -> TradingBotMainOrder:
    current = _now(now)
    order = session.exec(
        select(TradingBotMainOrder)
        .where(TradingBotMainOrder.id == order_id, TradingBotMainOrder.user_id == user_id)
        .with_for_update()
    ).first()
    if order is None:
        raise MainOrderLedgerError("main_order_not_found")
    if order.state not in expected:
        raise MainOrderLedgerError("main_order_invalid_transition")
    order.state = target
    safe_error_code = str(error_code or "")
    order.last_error_code = safe_error_code[:96] if re.fullmatch(r"[A-Za-z0-9_.-]{1,96}", safe_error_code) else "exchange_error"
    order.updated_at = current
    _append_event(
        session, order=order, event_type=event_type,
        payload={"error_code": order.last_error_code} if order.last_error_code else {},
        now=current,
    )
    session.flush()
    return order
