"""Fail-closed position sizing and risk policy for paper trading only.

This module computes a sizing preview; it cannot open positions or submit orders.
All monetary arithmetic is Decimal and all limits are product-side hard caps.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

ZERO = Decimal("0")
ONE = Decimal("1")
MAX_PRODUCT_LEVERAGE = Decimal("5")
RISK_PROFILES = {
    "conservative": (Decimal("1"), Decimal("3")),
    "aggressive": (Decimal("3"), Decimal("5")),
}


class PaperRiskError(ValueError):
    """Invalid paper risk policy or sizing input."""


def _decimal(value: Any, field: str, *, positive: bool = False) -> Decimal:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise PaperRiskError(f"invalid_{field}") from exc
    if not number.is_finite() or (positive and number <= ZERO):
        raise PaperRiskError(f"invalid_{field}")
    return number


def _strict_int(value: Any, field: str, *, minimum: int, maximum: int) -> int:
    if isinstance(value, bool):
        raise PaperRiskError(f"invalid_{field}")
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise PaperRiskError(f"invalid_{field}") from exc
    if str(value).strip() not in {str(parsed), f"+{parsed}"}:
        raise PaperRiskError(f"invalid_{field}")
    if not minimum <= parsed <= maximum:
        reason = {
            "max_concurrent_positions": "concurrent_position_limit_out_of_range",
            "max_daily_trades": "daily_trade_limit_out_of_range",
        }.get(field, f"invalid_{field}")
        raise PaperRiskError(reason)
    return parsed


def validate_paper_risk_settings(
    settings: dict[str, Any], *, initial_equity: Any
) -> dict[str, Any]:
    """Normalize user limits and reject values outside product policy."""
    if not isinstance(settings, dict):
        raise PaperRiskError("invalid_risk_settings")
    equity = _decimal(initial_equity, "initial_equity", positive=True)
    profile = str(settings.get("risk_profile", "conservative")).strip().lower()
    if profile not in RISK_PROFILES:
        raise PaperRiskError("invalid_risk_profile")

    allocation = _decimal(settings.get("allocation_usdt"), "allocation_usdt", positive=True)
    margin_pct_value = settings.get("max_margin_per_trade_pct")
    if margin_pct_value is not None:
        margin_pct = _decimal(margin_pct_value, "max_margin_per_trade_pct", positive=True)
        if not Decimal("0.1") <= margin_pct <= Decimal("100"):
            raise PaperRiskError("per_trade_margin_pct_out_of_range")
        margin = allocation * margin_pct / Decimal("100")
    else:
        margin = _decimal(settings.get("max_margin_per_trade_usdt"), "max_margin_per_trade_usdt", positive=True)
        margin_pct = margin / allocation * Decimal("100")
    risk_pct = _decimal(settings.get("risk_per_trade_pct"), "risk_per_trade_pct", positive=True)
    daily_loss_pct = _decimal(settings.get("max_daily_loss_pct"), "max_daily_loss_pct", positive=True)
    leverage = _decimal(settings.get("max_leverage"), "max_leverage", positive=True)

    min_lev, max_lev = RISK_PROFILES[profile]
    if allocation > equity:
        raise PaperRiskError("allocation_exceeds_paper_equity")
    if margin > allocation:
        raise PaperRiskError("per_trade_margin_exceeds_allocation")
    if not Decimal("0.1") <= risk_pct <= Decimal("2"):
        raise PaperRiskError("risk_per_trade_out_of_range")
    if not Decimal("0.5") <= daily_loss_pct <= Decimal("10"):
        raise PaperRiskError("daily_loss_limit_out_of_range")

    concurrent = _strict_int(settings.get("max_concurrent_positions", 1), "max_concurrent_positions", minimum=1, maximum=5)
    daily_trades = _strict_int(settings.get("max_daily_trades", 5), "max_daily_trades", minimum=1, maximum=20)
    if risk_pct * Decimal(concurrent) > daily_loss_pct:
        raise PaperRiskError("aggregate_open_risk_exceeds_daily_loss_limit")
    if leverage != leverage.to_integral_value() or not min_lev <= leverage <= max_lev or leverage > MAX_PRODUCT_LEVERAGE:
        raise PaperRiskError("leverage_outside_risk_profile")
    move_stop_to_breakeven = settings.get("move_stop_to_breakeven_after_tp1", True)
    if not isinstance(move_stop_to_breakeven, bool):
        raise PaperRiskError("invalid_breakeven_stop_setting")

    return {
        "risk_profile": profile,
        "allocation_usdt": format(allocation, "f"),
        "max_margin_per_trade_usdt": format(margin, "f"),
        "max_margin_per_trade_pct": format(margin_pct, "f"),
        "risk_per_trade_pct": format(risk_pct, "f"),
        "max_daily_loss_pct": format(daily_loss_pct, "f"),
        "max_concurrent_positions": concurrent,
        "max_daily_trades": daily_trades,
        "max_leverage": int(leverage),
        "move_stop_to_breakeven_after_tp1": move_stop_to_breakeven,
        "enabled": False,
        "execution_authorized": False,
    }


def calculate_paper_position_size(
    settings: dict[str, Any],
    *,
    initial_equity: Any,
    entry_price: Any,
    stop_loss: Any,
    side: str,
    leverage: Any,
) -> dict[str, Any]:
    """Return a risk-capped sizing preview; no trade or reservation is created."""
    policy = validate_paper_risk_settings(settings, initial_equity=initial_equity)
    entry = _decimal(entry_price, "entry_price", positive=True)
    stop = _decimal(stop_loss, "stop_loss", positive=True)
    lev = _decimal(leverage, "leverage", positive=True)
    direction = str(side).strip().lower()
    if direction not in {"long", "short"}:
        raise PaperRiskError("invalid_side")
    if (direction == "long" and not stop < entry) or (direction == "short" and not stop > entry):
        raise PaperRiskError("stop_loss_geometry_invalid")
    if lev != lev.to_integral_value():
        raise PaperRiskError("invalid_leverage")
    if lev > Decimal(policy["max_leverage"]):
        raise PaperRiskError("requested_leverage_exceeds_user_limit")

    equity = _decimal(initial_equity, "initial_equity", positive=True)
    allocation = Decimal(policy["allocation_usdt"])
    margin_cap = Decimal(policy["max_margin_per_trade_usdt"])
    risk_budget = equity * Decimal(policy["risk_per_trade_pct"]) / Decimal("100")
    stop_distance = abs(entry - stop) / entry
    risk_limited_notional = risk_budget / stop_distance
    capital_limited_notional = min(allocation, margin_cap) * lev
    notional = min(risk_limited_notional, capital_limited_notional)
    margin_required = notional / lev
    quantity = notional / entry
    estimated_stop_loss = notional * stop_distance
    return {
        "side": direction,
        "entry_price": format(entry, "f"),
        "stop_loss": format(stop, "f"),
        "leverage": int(lev),
        "risk_budget_usdt": format(risk_budget, "f"),
        "notional_usdt": format(notional, "f"),
        "margin_required_usdt": format(margin_required, "f"),
        "quantity": format(quantity, "f"),
        "estimated_stop_loss_usdt": format(estimated_stop_loss, "f"),
        "allocation_usdt": policy["allocation_usdt"],
        "execution_ready": False,
        "position_created": False,
        "execution_authorized": False,
        "disclaimer": "Sizing preview only. Fees, spread, depth, slippage and exchange constraints are not included.",
    }
