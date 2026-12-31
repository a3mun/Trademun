"""Low-rate, read-only reconciliation of persisted main-account OCO orders.

This worker never submits, cancels, or modifies exchange orders. It delegates to the
same API reconciliation path used by the authenticated manual endpoint.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any, Callable

from sqlmodel import Session, select

from api.models import TradingBotMainOrder, User


MAIN_OCO_RECONCILABLE_STATES = frozenset({
    "protection_installing",
    "protection_active",
    "reconciliation_required",
})


def _safe_error_code(value: Any) -> str:
    if isinstance(value, dict):
        value = value.get("blocker") or value.get("code") or "main_order_reconciliation_failed"
    raw = str(value or "main_order_reconciliation_failed").strip().lower()
    match = re.search(r"[a-z][a-z0-9_:-]{1,79}", raw)
    return match.group(0) if match else "main_order_reconciliation_failed"


def process_next_main_oco_reconciliation(
    session: Session,
    *,
    reconcile_fn: Callable[..., dict[str, Any]],
    now: datetime | None = None,
) -> dict[str, Any]:
    """Reconcile at most one oldest-updated OCO ledger order per scheduler cycle."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("reconciliation_time_must_be_timezone_aware")

    order = session.exec(
        select(TradingBotMainOrder)
        .where(TradingBotMainOrder.state.in_(MAIN_OCO_RECONCILABLE_STATES))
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

    if user is None:
        error_code = "main_order_user_not_found"
        unresolved = True
    else:
        request = SimpleNamespace(
            state=SimpleNamespace(_trademun_internal_oco_reconcile=True)
        )
        try:
            result = reconcile_fn(order_id, request, user, session)
            if not isinstance(result, dict) or result.get("ok") is not True:
                raise RuntimeError("main_order_reconciliation_invalid_result")
            state = str(result.get("state") or "").strip().lower()
            unresolved = state == "reconciliation_required"
            if unresolved:
                verification = result.get("position_verification")
                error_code = (
                    verification.get("error_code")
                    if isinstance(verification, dict)
                    else None
                ) or "main_order_reconciliation_required"
            elif state not in {"protection_active", "protection_completed", "position_closed"}:
                unresolved = True
                error_code = "main_order_reconciliation_state_unexpected"
            else:
                reconciled = 1
        except Exception as exc:
            session.rollback()
            error_code = _safe_error_code(getattr(exc, "detail", None) or exc)
            unresolved = True

    stats = {
        "orders_seen": 1,
        "reconciled": reconciled,
        "unresolved": int(unresolved),
        "errors": int(error_code is not None),
        "last_error_code": error_code,
        "last_order_id": order_id,
    }

    # Move attempted rows to the back of the queue even when exchange reads fail,
    # so one broken account cannot starve other users' order reconciliation.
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
