"""Low-rate, read-only reconciliation of persisted main-account orders.

The scheduler checks at most one oldest-updated ledger row per minute. It never
submits, cancels, or modifies exchange orders.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any, Callable

from sqlmodel import Session, select

from api.models import TradingBotMainOrder, User


MAIN_ENTRY_RECONCILABLE_STATES = frozenset({
    "submitted",
    "awaiting_fill",
    "entry_order_remainder_open",
    "order_status_unresolved",
    "position_not_found",
    "position_not_yet_visible",
    "position_match_ambiguous",
    "position_open_unprotected",
    "position_closed_pre_protection",
    "reconciliation_required",
})
MAIN_OCO_RECONCILABLE_STATES = frozenset({
    "protection_installing",
    "protection_active",
    "reconciliation_required",
})
MAIN_RECONCILABLE_STATES = MAIN_ENTRY_RECONCILABLE_STATES | MAIN_OCO_RECONCILABLE_STATES
MAIN_UNRESOLVED_STATES = (
    MAIN_ENTRY_RECONCILABLE_STATES
    | frozenset({"protection_installing"})
)


def _safe_error_code(value: Any) -> str:
    if isinstance(value, dict):
        value = value.get("blocker") or value.get("code") or "main_order_reconciliation_failed"
    raw = str(value or "main_order_reconciliation_failed").strip().lower()
    tokens = re.findall(r"[a-z][a-z0-9_:-]{1,79}", raw)
    return "_".join(tokens[:2])[:80] if tokens else "main_order_reconciliation_failed"


def _has_complete_oco_order_ids(order: TradingBotMainOrder) -> bool:
    try:
        pairs = json.loads(order.exit_orders_json or "[]")
    except (TypeError, ValueError, json.JSONDecodeError):
        return False
    if not isinstance(pairs, list) or len(pairs) != 3:
        return False
    targets = {item.get("target") for item in pairs if isinstance(item, dict)}
    if targets != {"TP1", "TP2", "TP3"}:
        return False
    all_ids: list[int] = []
    for item in pairs:
        raw_ids = item.get("exchange_order_ids") if isinstance(item, dict) else None
        if not isinstance(raw_ids, list) or len(raw_ids) != 2:
            return False
        for raw_id in raw_ids:
            if isinstance(raw_id, bool):
                return False
            try:
                order_id = int(raw_id)
            except (TypeError, ValueError):
                return False
            if order_id <= 0 or str(order_id) != str(raw_id):
                return False
            all_ids.append(order_id)
    return len(all_ids) == 6 and len(set(all_ids)) == 6


def process_next_main_order_reconciliation(
    session: Session,
    *,
    reconcile_entry_fn: Callable[..., dict[str, Any]],
    reconcile_oco_fn: Callable[..., dict[str, Any]],
    now: datetime | None = None,
) -> dict[str, Any]:
    """Reconcile at most one oldest-updated Main ledger order per scheduler cycle."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("reconciliation_time_must_be_timezone_aware")

    order = session.exec(
        select(TradingBotMainOrder)
        .where(TradingBotMainOrder.state.in_(MAIN_RECONCILABLE_STATES))
        .order_by(
            TradingBotMainOrder.updated_at.asc().nullsfirst(),
            TradingBotMainOrder.id.asc(),
        )
        .limit(1)
    ).first()
    if order is None:
        return {
            "orders_seen": 0,
            "reconciled": 0,
            "unresolved": 0,
            "errors": 0,
        }

    order_id = int(order.id)
    user = session.get(User, int(order.user_id))
    error_code: str | None = None
    unresolved = False
    reconciled = 0
    call_failed = False
    reconciliation_kind = "oco" if (
        order.state in MAIN_OCO_RECONCILABLE_STATES
        and (order.state != "reconciliation_required" or _has_complete_oco_order_ids(order))
    ) else "entry"

    if user is None:
        error_code = "main_order_user_not_found"
        unresolved = True
    else:
        request_state = (
            {"_trademun_internal_oco_reconcile": True}
            if reconciliation_kind == "oco"
            else {"_trademun_internal_entry_reconcile": True}
        )
        request = SimpleNamespace(state=SimpleNamespace(**request_state))
        selected_reconcile_fn = reconcile_oco_fn if reconciliation_kind == "oco" else reconcile_entry_fn
        try:
            result = selected_reconcile_fn(order_id, request, user, session)
            if not isinstance(result, dict) or result.get("ok") is not True:
                raise RuntimeError("main_order_reconciliation_invalid_result")
            state = str(result.get("state") or "").strip().lower()
            unresolved = state in MAIN_UNRESOLVED_STATES
            if unresolved:
                verification = result.get("position_verification")
                error_code = (
                    verification.get("error_code")
                    if isinstance(verification, dict)
                    else None
                ) or state
            elif state in {"protection_active", "protection_completed", "position_closed", "entry_canceled_unfilled", "rejected"}:
                reconciled = 1
            else:
                unresolved = True
                error_code = "main_order_reconciliation_state_unexpected"
                call_failed = True
        except Exception as exc:
            session.rollback()
            error_code = _safe_error_code(getattr(exc, "detail", None) or exc)
            unresolved = True
            call_failed = True

    stats = {
        "orders_seen": 1,
        "reconciled": reconciled,
        "unresolved": int(unresolved),
        "errors": int(call_failed),
        "last_error_code": error_code,
        "last_order_id": order_id,
        "reconciliation_kind": reconciliation_kind,
    }

    # Rotate attempted rows even on exchange errors so one account cannot starve others.
    try:
        refreshed = session.get(TradingBotMainOrder, order_id)
        if refreshed is not None:
            refreshed.updated_at = current
            if error_code is not None:
                refreshed.last_error_code = error_code
            elif not unresolved:
                refreshed.last_error_code = None
            session.add(refreshed)
            session.commit()
    except Exception:
        session.rollback()
        stats["errors"] = 1
        stats["unresolved"] = 1
        stats["last_error_code"] = "main_reconciler_ledger_update_failed"

    return stats
