"""Fail-closed orchestration for canceling one persisted Nobitex OCO pair.

The caller must provide authenticated exact-ID read and cancel callbacks. This
module never constructs a client, reads credentials, or contacts the exchange.
"""
from __future__ import annotations

from typing import Any, Callable


class MainOcoCancellationError(ValueError):
    """Stable validation error for one OCO-pair cancellation attempt."""


_OPEN_STATUSES = frozenset({"active", "inactive"})
_TERMINAL_STATUSES = frozenset({"canceled", "done"})
_KNOWN_STATUSES = _OPEN_STATUSES | _TERMINAL_STATUSES | {"new"}


def _canonical_order_id(value: Any) -> int:
    if isinstance(value, bool):
        raise MainOcoCancellationError("invalid_oco_order_id")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, str) and value.isascii() and value.isdigit() and value == str(int(value)):
        parsed = int(value)
    else:
        raise MainOcoCancellationError("invalid_oco_order_id")
    if parsed <= 0:
        raise MainOcoCancellationError("invalid_oco_order_id")
    return parsed


def _read_exact_pair(
    order_ids: tuple[int, int],
    read_order: Callable[[int], dict[str, Any]],
) -> tuple[dict[int, dict[str, Any]], dict[int, str]]:
    snapshots: dict[int, dict[str, Any]] = {}
    statuses: dict[int, str] = {}
    for expected_id in order_ids:
        snapshot = read_order(expected_id)
        if not isinstance(snapshot, dict):
            raise MainOcoCancellationError("oco_cancel_snapshot_unavailable")
        observed_id = _canonical_order_id(snapshot.get("id"))
        if observed_id != expected_id:
            raise MainOcoCancellationError("oco_cancel_snapshot_id_mismatch")
        expected_pair_id = order_ids[1] if expected_id == order_ids[0] else order_ids[0]
        observed_pair_id = _canonical_order_id(snapshot.get("pairId"))
        if observed_pair_id != expected_pair_id:
            raise MainOcoCancellationError("oco_cancel_snapshot_pair_mismatch")
        # Unknown exchange states are not malformed identity data. Preserve
        # them as unresolved so the caller can fail closed without a write.
        status = str(snapshot.get("status") or "").strip().lower()
        snapshots[expected_id] = snapshot
        statuses[expected_id] = status
    return snapshots, statuses


def cancel_main_oco_pair_safely(
    *,
    order_ids: list[Any],
    read_order: Callable[[int], dict[str, Any]],
    cancel_order: Callable[[int], dict[str, Any]],
) -> dict[str, Any]:
    """Cancel at most one member, then re-read both exact IDs before reporting.

    A pair already executed is never treated as canceled. Any mixed, New, or
    unknown state remains unresolved, and replacement exits must stay blocked.
    """
    if not isinstance(order_ids, list) or len(order_ids) != 2:
        raise MainOcoCancellationError("two_oco_order_ids_required")
    normalized = tuple(_canonical_order_id(value) for value in order_ids)
    if normalized[0] == normalized[1]:
        raise MainOcoCancellationError("duplicate_oco_order_id")

    _, before = _read_exact_pair(normalized, read_order)
    before_values = set(before.values())
    if before_values == {"canceled"}:
        return {
            "outcome": "canceled",
            "cancel_requested_order_id": None,
            "before": {str(key): value for key, value in before.items()},
            "after": {str(key): value for key, value in before.items()},
            "cancel_response_verified": False,
        }
    if "done" in before_values:
        return {
            "outcome": "executed_unverified",
            "cancel_requested_order_id": None,
            "before": {str(key): value for key, value in before.items()},
            "after": {str(key): value for key, value in before.items()},
            "cancel_response_verified": False,
        }
    if "new" in before_values or before_values not in (
        {"active"}, {"inactive"}, {"active", "inactive"},
    ):
        return {
            "outcome": "reconciliation_required",
            "cancel_requested_order_id": None,
            "before": {str(key): value for key, value in before.items()},
            "after": {str(key): value for key, value in before.items()},
            "cancel_response_verified": False,
        }

    # Nobitex cancels the paired OCO member as part of this single request.
    # If the request times out, still read both IDs to discover whether it landed.
    cancel_id = next((key for key in normalized if before[key] == "active"), normalized[0])
    cancel_response_verified = False
    try:
        response = cancel_order(cancel_id)
        response_order = response.get("order") if isinstance(response, dict) else None
        documented_ack = (
            isinstance(response, dict)
            and str(response.get("status") or "").strip().lower() == "ok"
            and str(response.get("updatedStatus") or "").strip().lower() == "canceled"
        )
        exact_order_ack = (
            isinstance(response_order, dict)
            and _canonical_order_id(response_order.get("id")) == cancel_id
            and str(response_order.get("status") or "").strip().lower() == "canceled"
        )
        cancel_response_verified = documented_ack or exact_order_ack
    except Exception:
        # The write may have reached the exchange despite a transport failure.
        # Exact-ID reads below, not the exception, determine the final outcome.
        cancel_response_verified = False

    _, after = _read_exact_pair(normalized, read_order)
    after_values = set(after.values())
    if after_values == {"canceled"}:
        outcome = "canceled"
    elif "done" in after_values:
        outcome = "executed_unverified"
    else:
        outcome = "reconciliation_required"

    return {
        "outcome": outcome,
        "cancel_requested_order_id": cancel_id,
        "before": {str(key): value for key, value in before.items()},
        "after": {str(key): value for key, value in after.items()},
        "cancel_response_verified": cancel_response_verified,
    }
