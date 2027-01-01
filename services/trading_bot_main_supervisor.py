"""Main/Live position supervisor and fee-aware TP1 -> Breakeven stop mover.

Pure, dependency-injected coordination logic with zero hardcoded network calls
and zero automatic retries on ambiguous exchange errors. Missing or mismatched
exchange snapshots always fail closed without touching protective orders.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR
from typing import Any, Callable

from services.trading_bot_main_audit_log import build_main_audit_event
from services.trading_bot_main_orchestrator import AMBIGUOUS_ERROR_CODES


class MainSupervisorError(ValueError):
    """Raised when supervisor pricing or side inputs are invalid."""


def _to_decimal(value: Any, *, field: str, positive: bool = False) -> Decimal:
    if value is None or isinstance(value, bool):
        raise MainSupervisorError(f"invalid_{field}")
    try:
        dec = Decimal(str(value).strip())
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise MainSupervisorError(f"invalid_{field}") from exc
    if not dec.is_finite():
        raise MainSupervisorError(f"invalid_{field}")
    if positive and dec <= Decimal("0"):
        raise MainSupervisorError(f"invalid_{field}")
    if not positive and dec < Decimal("0"):
        raise MainSupervisorError(f"invalid_{field}")
    return dec


def _format_decimal(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _round_to_step(value: Decimal, step: Decimal, *, round_up: bool) -> Decimal:
    if step <= Decimal("0"):
        raise MainSupervisorError("invalid_price_step")
    rounding = ROUND_CEILING if round_up else ROUND_FLOOR
    units = (value / step).to_integral_value(rounding=rounding)
    return units * step


def compute_fee_aware_breakeven_stop(
    *,
    side: str,
    entry_price: Any,
    current_stop_price: Any,
    price_step: Any,
    fee_rate_per_side: Any = "0.0013",
) -> Decimal:
    """Compute a fee-aware breakeven stop rounded protectively to price_step.

    Never loosens an existing stop: returns ``current_stop_price`` if it is
    already at or better than the computed breakeven threshold.
    """
    normalized_side = str(side or "").strip().lower()
    if normalized_side not in {"long", "short"}:
        raise MainSupervisorError("invalid_side")

    entry = _to_decimal(entry_price, field="entry_price", positive=True)
    current_stop = _to_decimal(current_stop_price, field="current_stop_price", positive=True)
    step = _to_decimal(price_step, field="price_step", positive=True)
    fee_rate = _to_decimal(fee_rate_per_side, field="fee_rate_per_side", positive=False)
    if fee_rate >= Decimal("0.5"):
        raise MainSupervisorError("invalid_fee_rate_per_side")

    round_trip_fee = fee_rate * Decimal("2")
    if normalized_side == "long":
        raw_be = entry * (Decimal("1") + round_trip_fee)
        target = _round_to_step(raw_be, step, round_up=True)
        return current_stop if current_stop >= target else target

    raw_be = entry * (Decimal("1") - round_trip_fee)
    target = _round_to_step(raw_be, step, round_up=False)
    if raw_be <= Decimal("0") or target <= Decimal("0"):
        raise MainSupervisorError("invalid_breakeven_stop")
    return current_stop if current_stop <= target else target


def _validate_position_snapshot(
    *,
    snapshot: dict[str, Any] | None,
    expected_position_id: int,
    expected_side: str,
) -> tuple[bool, str | None]:
    if not isinstance(snapshot, dict):
        return False, "position_snapshot_missing"
    status = str(snapshot.get("status") or snapshot.get("position_status") or "").strip().lower()
    if status != "open":
        return False, "position_not_open"
    raw_id = snapshot.get("id", snapshot.get("position_id"))
    try:
        actual_id = int(str(raw_id).strip())
    except (TypeError, ValueError):
        return False, "position_id_mismatch"
    if actual_id != expected_position_id:
        return False, "position_id_mismatch"
    actual_side = str(snapshot.get("side") or "").strip().lower()
    if actual_side != expected_side:
        return False, "position_side_mismatch"
    raw_remaining = snapshot.get("remaining_liability", snapshot.get("liability"))
    if raw_remaining is None:
        return False, "position_liability_missing"
    try:
        remaining = _to_decimal(raw_remaining, field="remaining_liability", positive=False)
    except MainSupervisorError:
        return False, "position_liability_invalid"
    if remaining <= Decimal("0"):
        return False, "position_no_remaining_liability"
    return True, None


def supervise_main_position_tp1_breakeven(
    *,
    user_id: Any,
    symbol: str,
    side: str,
    position_id: int,
    entry_price: Any,
    current_stop_price: Any,
    price_step: Any,
    move_stop_to_breakeven_after_tp1: bool,
    tp1_filled: bool,
    position_snapshot: dict[str, Any] | None,
    fee_rate_per_side: Any = "0.0013",
    already_moved_to_breakeven: bool = False,
    replace_stop_fn: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Supervise a single open Main position and move SL to breakeven after TP1.

    Strictly fail-closed: halts without moving SL on missing/mismatched snapshots,
    never loosens SL, idempotent if already at breakeven, and zero auto-retry on
    ambiguous errors.
    """
    normalized_side = str(side or "").strip().lower()
    normalized_symbol = str(symbol or "").strip().upper()
    audit_events: list[dict[str, Any]] = []

    def _base_response(
        status: str,
        *,
        stop_moved: bool = False,
        new_stop_price: str | None = None,
        blocker: str | None = None,
        requires_manual_reconciliation: bool = False,
    ) -> dict[str, Any]:
        return {
            "status": status,
            "symbol": normalized_symbol,
            "position_id": position_id,
            "side": normalized_side,
            "stop_moved": stop_moved,
            "new_stop_price": new_stop_price,
            "blocker": blocker,
            "requires_manual_reconciliation": requires_manual_reconciliation,
            "audit_events": audit_events,
            "mode": "semi_auto",
            "manual_approval_required": True,
            "withdrawals_enabled": False,
        }

    if not move_stop_to_breakeven_after_tp1:
        return _base_response("disabled_by_settings")

    if already_moved_to_breakeven:
        return _base_response("already_at_breakeven")

    if not tp1_filled:
        return _base_response("awaiting_tp1")

    snap_ok, snap_blocker = _validate_position_snapshot(
        snapshot=position_snapshot,
        expected_position_id=position_id,
        expected_side=normalized_side,
    )
    if not snap_ok:
        audit_events.append(
            build_main_audit_event(
                event_type="restart_mismatch_halted",
                user_id=user_id,
                symbol=normalized_symbol,
                status="snapshot_mismatch_halted",
                blocker=snap_blocker,
                metadata={"position_id": position_id},
            )
        )
        return _base_response(
            "snapshot_mismatch_halted",
            blocker=snap_blocker,
            requires_manual_reconciliation=True,
        )

    current_stop = _to_decimal(current_stop_price, field="current_stop_price", positive=True)
    target_stop = compute_fee_aware_breakeven_stop(
        side=normalized_side,
        entry_price=entry_price,
        current_stop_price=current_stop,
        price_step=price_step,
        fee_rate_per_side=fee_rate_per_side,
    )

    if target_stop == current_stop:
        return _base_response(
            "already_at_breakeven",
            new_stop_price=_format_decimal(current_stop),
        )

    formatted_target = _format_decimal(target_stop)
    if replace_stop_fn is None:
        return _base_response(
            "breakeven_move_planned",
            new_stop_price=formatted_target,
        )

    try:
        exchange_result = replace_stop_fn(
            position_id=position_id,
            new_stop_price=formatted_target,
        )
    except Exception as exc:
        code = str(exc).strip() or exc.__class__.__name__
        is_ambiguous = isinstance(exc, TimeoutError) or code in AMBIGUOUS_ERROR_CODES
        audit_events.append(
            build_main_audit_event(
                event_type="ambiguous_entry_halted" if is_ambiguous else "oco_leg_failed",
                user_id=user_id,
                symbol=normalized_symbol,
                status="ambiguous_stop_move_halted" if is_ambiguous else "stop_move_failed",
                blocker=code,
                metadata={"position_id": position_id, "target_stop": formatted_target},
            )
        )
        return _base_response(
            "ambiguous_stop_move_halted" if is_ambiguous else "stop_move_failed",
            new_stop_price=formatted_target,
            blocker=code,
            requires_manual_reconciliation=is_ambiguous,
        )

    audit_events.append(
        build_main_audit_event(
            event_type="position_protected",
            user_id=user_id,
            symbol=normalized_symbol,
            status="breakeven_stop_moved",
            metadata={
                "position_id": position_id,
                "previous_stop": _format_decimal(current_stop),
                "new_stop_price": formatted_target,
                "exchange_status": (
                    exchange_result.get("status") if isinstance(exchange_result, dict) else None
                ),
            },
        )
    )
    return _base_response(
        "breakeven_stop_moved",
        stop_moved=True,
        new_stop_price=formatted_target,
    )
