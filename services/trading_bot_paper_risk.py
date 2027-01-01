"""Fail-closed position sizing and risk policy for paper trading only.

This module computes a sizing preview; it cannot open positions or submit orders.
All monetary arithmetic is Decimal and all limits are product-side hard caps.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any
from services.trading_bot_paper_costs import MAX_PAPER_FEE_RATE, MAX_PAPER_SLIPPAGE_RATE

ZERO = Decimal("0")
ONE = Decimal("1")
MAX_PRODUCT_LEVERAGE = Decimal("10")
RISK_PROFILES = {
    "conservative": (Decimal("1"), Decimal("3")),
    "aggressive": (Decimal("3"), Decimal("5.5")),
    "high_leverage": (Decimal("6"), Decimal("10")),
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
    settings: dict[str, Any], *, initial_equity: Any, require_risk_acknowledgement: bool = True,
    max_allowed_concurrent_positions: int = 5,
    max_allowed_daily_trades: int = 20,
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
    margin_mode = str(
        settings.get("max_margin_per_trade_mode")
        or ("percentage" if margin_pct_value is not None else "fixed")
    ).strip().lower()
    if margin_mode not in {"percentage", "fixed"}:
        raise PaperRiskError("invalid_max_margin_per_trade_mode")
    if margin_mode == "percentage":
        if margin_pct_value is None:
            raise PaperRiskError("invalid_max_margin_per_trade_pct")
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

    concurrent = _strict_int(
        settings.get("max_concurrent_positions", 1),
        "max_concurrent_positions", minimum=1,
        maximum=max(1, min(int(max_allowed_concurrent_positions), 10)),
    )
    daily_trades = _strict_int(settings.get("max_daily_trades", 10), "max_daily_trades", minimum=1, maximum=max(1, min(int(max_allowed_daily_trades), 20)))
    if risk_pct * Decimal(concurrent) > daily_loss_pct:
        raise PaperRiskError("aggregate_open_risk_exceeds_daily_loss_limit")
    risk_disclaimer_accepted = settings.get("risk_disclaimer_accepted", False)
    risk_acknowledged = settings.get("risk_acknowledged", False)
    if not isinstance(risk_disclaimer_accepted, bool) or not isinstance(risk_acknowledged, bool):
        raise PaperRiskError("invalid_risk_acknowledgement")
    if leverage * Decimal("2") != (leverage * Decimal("2")).to_integral_value() or not min_lev <= leverage <= max_lev or leverage > MAX_PRODUCT_LEVERAGE:
        raise PaperRiskError("leverage_outside_risk_profile")
    if require_risk_acknowledgement and leverage > Decimal("5.5") and (profile != "high_leverage" or risk_acknowledged is not True):
        raise PaperRiskError("high_leverage_acknowledgement_required")
    move_stop_to_breakeven = settings.get("move_stop_to_breakeven_after_tp1", True)
    if not isinstance(move_stop_to_breakeven, bool):
        raise PaperRiskError("invalid_breakeven_stop_setting")

    return {
        "risk_profile": profile,
        "allocation_usdt": format(allocation, "f"),
        "max_margin_per_trade_usdt": format(margin, "f"),
        "max_margin_per_trade_pct": format(margin_pct, "f"),
        "max_margin_per_trade_mode": margin_mode,
        "risk_per_trade_pct": format(risk_pct, "f"),
        "max_daily_loss_pct": format(daily_loss_pct, "f"),
        "max_concurrent_positions": concurrent,
        "max_daily_trades": daily_trades,
        "max_leverage": float(leverage),
        "risk_acknowledged": risk_acknowledged,
        "risk_disclaimer_accepted": risk_disclaimer_accepted,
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
    allocation_equity: Any | None = None,
    committed_margin: Any = "0",
    max_allowed_concurrent_positions: int = 5,
    max_allowed_daily_trades: int = 20,
    fee_rate: Any = "0",
    entry_slippage_rate: Any = "0",
    exit_slippage_rate: Any = "0",
    min_notional: Any | None = None,
) -> dict[str, Any]:
    """Return a cost-aware risk-capped sizing preview; no funds are reserved.

    initial_equity is the live equity basis for the per-trade risk budget.
    allocation_equity is the immutable session starting balance used only to
    validate the total trading allocation. Fees must not invalidate a valid
    allocation on the second or later entry.
    """
    policy = validate_paper_risk_settings(
        settings,
        initial_equity=allocation_equity if allocation_equity is not None else initial_equity,
        max_allowed_concurrent_positions=max_allowed_concurrent_positions,
        max_allowed_daily_trades=max_allowed_daily_trades,
    )
    entry = _decimal(entry_price, "entry_price", positive=True)
    stop = _decimal(stop_loss, "stop_loss", positive=True)
    lev = _decimal(leverage, "leverage", positive=True)
    direction = str(side).strip().lower()
    if direction not in {"long", "short"}:
        raise PaperRiskError("invalid_side")
    if (direction == "long" and not stop < entry) or (direction == "short" and not stop > entry):
        raise PaperRiskError("stop_loss_geometry_invalid")
    if lev * Decimal("2") != (lev * Decimal("2")).to_integral_value():
        raise PaperRiskError("invalid_leverage_half_step")
    if lev > Decimal(policy["max_leverage"]):
        raise PaperRiskError("requested_leverage_exceeds_user_limit")

    equity = _decimal(initial_equity, "initial_equity", positive=True)
    allocation = Decimal(policy["allocation_usdt"])
    margin_cap = Decimal(policy["max_margin_per_trade_usdt"])
    committed = _decimal(committed_margin, "committed_margin")
    if committed < ZERO:
        raise PaperRiskError("invalid_committed_margin")
    remaining_allocation = allocation - committed
    if remaining_allocation <= ZERO:
        raise PaperRiskError("paper_allocation_exhausted")
    risk_budget = equity * Decimal(policy["risk_per_trade_pct"]) / Decimal("100")
    fee = _decimal(fee_rate, "fee_rate")
    entry_slippage = _decimal(entry_slippage_rate, "entry_slippage_rate")
    exit_slippage = _decimal(exit_slippage_rate, "exit_slippage_rate")
    if fee < ZERO or fee > MAX_PAPER_FEE_RATE or entry_slippage < ZERO or entry_slippage > MAX_PAPER_SLIPPAGE_RATE or exit_slippage < ZERO or exit_slippage > MAX_PAPER_SLIPPAGE_RATE:
        raise PaperRiskError("invalid_execution_cost_assumptions")

    # Model adverse fills on both sides. The quantity is based on the signal
    # entry notional, while the risk budget includes price loss + both fees.
    if direction == "long":
        entry_fill = entry * (ONE + entry_slippage)
        stop_fill = stop * (ONE - exit_slippage)
        gross_loss_per_unit = entry_fill - stop_fill
    else:
        entry_fill = entry * (ONE - entry_slippage)
        stop_fill = stop * (ONE + exit_slippage)
        gross_loss_per_unit = stop_fill - entry_fill
    entry_fee_per_unit = entry_fill * fee
    exit_fee_per_unit = stop_fill * fee
    total_loss_per_unit = gross_loss_per_unit + entry_fee_per_unit + exit_fee_per_unit
    if total_loss_per_unit <= ZERO:
        raise PaperRiskError("invalid_cost_adjusted_stop_loss")
    cost_adjusted_stop_distance = total_loss_per_unit / entry
    risk_limited_notional = risk_budget / cost_adjusted_stop_distance
    capital_limited_notional = min(remaining_allocation, margin_cap) * lev
    notional = min(risk_limited_notional, capital_limited_notional)
    minimum = _decimal(min_notional, "min_notional", positive=True) if min_notional is not None else None
    if minimum is not None and notional < minimum:
        raise PaperRiskError("position_below_exchange_minimum")
    margin_required = notional / lev
    quantity = notional / entry
    estimated_price_loss = quantity * gross_loss_per_unit
    estimated_entry_fee = quantity * entry_fee_per_unit
    estimated_exit_fee = quantity * exit_fee_per_unit
    estimated_total_cost = estimated_entry_fee + estimated_exit_fee
    estimated_stop_loss = estimated_price_loss + estimated_total_cost
    return {
        "side": direction,
        "entry_price": format(entry, "f"),
        "stop_loss": format(stop, "f"),
        "leverage": float(lev),
        "risk_budget_usdt": format(risk_budget, "f"),
        "notional_usdt": format(notional, "f"),
        "margin_required_usdt": format(margin_required, "f"),
        "margin_calculation": "notional_divided_by_effective_leverage",
        "margin_includes_entry_fee": False,
        "quantity": format(quantity, "f"),
        "estimated_stop_loss_usdt": format(estimated_stop_loss, "f"),
        "estimated_price_loss_usdt": format(estimated_price_loss, "f"),
        "estimated_entry_fee_usdt": format(estimated_entry_fee, "f"),
        "estimated_exit_fee_usdt": format(estimated_exit_fee, "f"),
        "estimated_total_cost_usdt": format(estimated_total_cost, "f"), "estimated_entry_slippage_usdt": format(quantity * abs(entry_fill - entry), "f"), "estimated_exit_slippage_usdt": format(quantity * abs(stop - stop_fill), "f"),
        "estimated_stop_loss_margin_pct": format(
            estimated_stop_loss / margin_required * Decimal("100") if margin_required > ZERO else ZERO, "f"
        ),
        "risk_budget_utilization_pct": format(
            estimated_stop_loss / risk_budget * Decimal("100") if risk_budget > ZERO else ZERO, "f"
        ),
        "fee_rate_per_side": format(fee, "f"),
        "entry_slippage_rate": format(entry_slippage, "f"),
        "exit_slippage_rate": format(exit_slippage, "f"),
        "allocation_usdt": policy["allocation_usdt"],
        "committed_margin_usdt": format(committed, "f"),
        "remaining_allocation_usdt": format(remaining_allocation, "f"),
        "execution_ready": False,
        "position_created": False,
        "execution_authorized": False,
        "disclaimer": "Sizing preview includes configured entry/exit fee and adverse slippage assumptions. Actual order-book depth, exchange rounding, funding/renewal fees and execution price may differ.",
    }
