"""Pure Decimal funding/rollover fee reconciliation helper for Main/Live accounts.

Zero network calls and zero database side effects. Missing or non-finite inputs
fail closed with ``funding_invalid_input``.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any


def _parse_finite_decimal(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        dec = Decimal(text)
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not dec.is_finite():
        return None
    return dec


def _format_decimal(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def reconcile_funding_rollover(
    *,
    local_accrued_usdt: Any,
    exchange_reported_usdt: Any,
    tolerance_usdt: Any = "0.01",
) -> dict[str, Any]:
    """Compare locally accrued funding/rollover fees against exchange reports."""
    local_val = _parse_finite_decimal(local_accrued_usdt)
    exchange_val = _parse_finite_decimal(exchange_reported_usdt)
    tolerance_val = _parse_finite_decimal(tolerance_usdt)

    if (
        local_val is None
        or exchange_val is None
        or tolerance_val is None
        or tolerance_val < Decimal("0")
    ):
        return {
            "status": "funding_invalid_input",
            "matched": False,
            "blocker": "invalid_amount",
            "local_accrued_usdt": None,
            "exchange_reported_usdt": None,
            "diff_usdt": None,
            "tolerance_usdt": _format_decimal(tolerance_val) if tolerance_val is not None and tolerance_val >= Decimal("0") else None,
        }

    diff = exchange_val - local_val
    matched = abs(diff) <= tolerance_val
    return {
        "status": "funding_matched" if matched else "funding_mismatch",
        "matched": matched,
        "blocker": None if matched else "funding_diff_exceeds_tolerance",
        "local_accrued_usdt": _format_decimal(local_val),
        "exchange_reported_usdt": _format_decimal(exchange_val),
        "diff_usdt": _format_decimal(diff),
        "tolerance_usdt": _format_decimal(tolerance_val),
    }
  
