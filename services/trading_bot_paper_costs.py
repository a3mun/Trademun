"""Explicit user-estimated execution costs for paper-only simulations."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any


class PaperExecutionCostError(ValueError):
    """Invalid or missing paper execution-cost assumptions."""


def _rate(value: Any, field: str, *, maximum: Decimal) -> Decimal:
    try:
        rate = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise PaperExecutionCostError(f"invalid_{field}") from exc
    if not rate.is_finite() or rate < 0 or rate > maximum:
        raise PaperExecutionCostError(f"invalid_{field}")
    return rate


def validate_paper_execution_costs(
    *, fee_rate: Any, exit_slippage_rate: Any
) -> dict[str, str | bool]:
    """Normalize user-entered assumptions; renewal costs remain unsupported."""
    fee = _rate(fee_rate, "fee_rate", maximum=Decimal("0.1"))
    slippage = _rate(
        exit_slippage_rate, "exit_slippage_rate", maximum=Decimal("0.05")
    )
    return {
        "fee_rate": format(fee, "f"),
        "exit_slippage_rate": format(slippage, "f"),
        "renewal_fee_per_candle": "0",
        "cost_source": "user_estimate",
        "user_confirmed": True,
        "execution_authorized": False,
    }
