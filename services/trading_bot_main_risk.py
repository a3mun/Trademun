"""Conservative main-account sizing and target PnL estimates.

This module is calculation-only. It never submits orders or reserves funds.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_DOWN
from typing import Any


class MainTradingRiskError(ValueError):
    """Fail-closed sizing error."""


ZERO = Decimal("0")
ONE = Decimal("1")


def _d(value: Any, code: str, *, positive: bool = False) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise MainTradingRiskError(code) from exc
    if not result.is_finite() or (positive and result <= ZERO):
        raise MainTradingRiskError(code)
    return result


def _targets(value: Any, fallback: Any) -> list[tuple[str, Decimal]]:
    rows = value if isinstance(value, list) else []
    result: list[tuple[str, Decimal]] = []
    for index, item in enumerate(rows[:3], start=1):
        raw = item
        label = f"TP{index}"
        if isinstance(item, dict):
            raw = item.get("price", item.get("value", item.get("target")))
            candidate_label = item.get("label")
            if isinstance(candidate_label, str) and candidate_label.strip():
                label = candidate_label.strip()[:16]
        try:
            price = _d(raw, "invalid_take_profit", positive=True)
        except MainTradingRiskError:
            continue
        result.append((label, price))
    if not result and fallback is not None:
        result.append(("TP", _d(fallback, "invalid_take_profit", positive=True)))
    return result


def calculate_main_position_risk(
    *,
    settings: dict[str, Any],
    market: dict[str, Any],
    direction: str,
    leverage: Any,
    entry_price: Any,
    stop_loss: Any,
    take_profit_levels: Any,
    fallback_take_profit: Any,
    free_margin_usdt: Any,
    committed_margin_usdt: Any,
    delegation_limit: Any,
    open_positions: int,
    open_orders: int,
    entry_slippage_rate: Any | None = None,
    exit_slippage_rate: Any | None = None,
    max_quantity: Any | None = None,
    quantity_step: Any | None = None,
) -> dict[str, Any]:
    """Calculate a risk-capped estimate using fresh account constraints."""
    side = {"long": "buy", "short": "sell"}.get(str(direction).lower())
    if side is None:
        raise MainTradingRiskError("invalid_main_direction")
    entry = _d(entry_price, "invalid_entry_price", positive=True)
    stop = _d(stop_loss, "invalid_stop_loss", positive=True)
    lev = _d(leverage, "invalid_requested_leverage", positive=True)
    free_margin = _d(free_margin_usdt, "invalid_free_margin")
    committed = _d(committed_margin_usdt, "invalid_committed_margin")
    delegation = _d(delegation_limit, "invalid_delegation_limit", positive=True)
    if free_margin <= ZERO or committed < ZERO:
        raise MainTradingRiskError("main_margin_unavailable")
    if lev * Decimal("2") != (lev * Decimal("2")).to_integral_value():
        raise MainTradingRiskError("leverage_half_step_required")
    if lev > _d(settings.get("max_leverage"), "invalid_configured_leverage", positive=True):
        raise MainTradingRiskError("requested_leverage_exceeds_user_limit")
    market_leverage = _d(market.get("max_leverage"), "main_market_leverage_unknown", positive=True)
    if lev > market_leverage:
        raise MainTradingRiskError("requested_leverage_exceeds_market_limit")
    if market.get("market_active") is not True:
        raise MainTradingRiskError("main_market_not_active")
    if market.get("buy_enabled" if side == "buy" else "sell_enabled") is not True:
        raise MainTradingRiskError("main_market_side_disabled")
    if market.get("pool_status") == "inactive":
        raise MainTradingRiskError("main_liquidity_pool_inactive")
    if (str(direction).lower() == "long" and stop >= entry) or (
        str(direction).lower() == "short" and stop <= entry
    ):
        raise MainTradingRiskError("stop_loss_geometry_invalid")
    if isinstance(open_positions, bool) or not isinstance(open_positions, int) or open_positions < 0:
        raise MainTradingRiskError("main_positions_unavailable")
    if isinstance(open_orders, bool) or not isinstance(open_orders, int) or open_orders < 0:
        raise MainTradingRiskError("main_open_orders_unknown")
    if open_orders:
        raise MainTradingRiskError("main_open_margin_orders_present")
    max_positions = settings.get("max_concurrent_positions")
    if isinstance(max_positions, bool) or not isinstance(max_positions, int) or max_positions < 1:
        raise MainTradingRiskError("invalid_main_position_limit")
    if open_positions >= max_positions:
        raise MainTradingRiskError("main_position_capacity_exhausted")

    allocation = _d(settings.get("allocation_usdt"), "invalid_main_allocation", positive=True)
    margin_cap = _d(settings.get("max_margin_per_trade_usdt"), "invalid_main_trade_margin", positive=True)
    remaining_allocation = allocation - committed
    if remaining_allocation <= ZERO:
        raise MainTradingRiskError("main_allocation_exhausted")
    risk_pct = _d(settings.get("risk_per_trade_pct"), "invalid_main_risk_percent", positive=True)
    daily_loss_pct = _d(settings.get("max_daily_loss_pct"), "invalid_main_daily_loss_percent", positive=True)
    if not Decimal("0.1") <= risk_pct <= Decimal("2") or not Decimal("0.5") <= daily_loss_pct <= Decimal("10"):
        raise MainTradingRiskError("main_risk_settings_invalid")

    fee = _d(settings.get("fee_rate"), "invalid_main_fee_rate")
    configured_slippage = _d(settings.get("slippage_rate"), "invalid_main_slippage_rate")
    entry_slippage = _d(
        configured_slippage if entry_slippage_rate is None else entry_slippage_rate,
        "invalid_main_entry_slippage_rate",
    )
    exit_slippage = _d(
        configured_slippage if exit_slippage_rate is None else exit_slippage_rate,
        "invalid_main_exit_slippage_rate",
    )
    if (
        fee < ZERO or fee >= ONE
        or configured_slippage < ZERO or configured_slippage >= ONE
        or entry_slippage < ZERO or entry_slippage >= ONE
        or exit_slippage < ZERO or exit_slippage >= ONE
    ):
        raise MainTradingRiskError("invalid_execution_cost_assumptions")

    # Use only currently free funds as the risk-equity basis. Locked collateral
    # is not counted as available risk capital a second time.
    risk_equity = min(free_margin, remaining_allocation)
    risk_budget = risk_equity * risk_pct / Decimal("100")
    margin_cap_now = min(free_margin, remaining_allocation, margin_cap)
    if margin_cap_now <= ZERO or risk_budget <= ZERO:
        raise MainTradingRiskError("main_margin_capacity_exhausted")

    if str(direction).lower() == "long":
        entry_fill = entry * (ONE + entry_slippage)
        stop_fill = stop * (ONE - exit_slippage)
        loss_per_unit = entry_fill - stop_fill
    else:
        entry_fill = entry * (ONE - entry_slippage)
        stop_fill = stop * (ONE + exit_slippage)
        loss_per_unit = stop_fill - entry_fill
    entry_fee_per_unit = entry_fill * fee
    stop_exit_fee_per_unit = stop_fill * fee
    loss_per_unit += entry_fee_per_unit + stop_exit_fee_per_unit
    if loss_per_unit <= ZERO:
        raise MainTradingRiskError("invalid_cost_adjusted_stop_loss")

    risk_limited_notional = risk_budget * entry / loss_per_unit
    capital_limited_notional = margin_cap_now * lev
    delegation_notional = delegation if side == "buy" else delegation * entry
    quantity_limited_notional = (
        _d(max_quantity, "invalid_orderbook_quantity_cap", positive=True) * entry
        if max_quantity is not None else capital_limited_notional
    )
    notional = min(
        risk_limited_notional,
        capital_limited_notional,
        delegation_notional,
        quantity_limited_notional,
    )
    if notional <= ZERO:
        raise MainTradingRiskError("main_delegation_limit_exhausted")
    step = (
        _d(quantity_step, "invalid_exchange_amount_step", positive=True)
        if quantity_step is not None else None
    )

    def floor_quantity(value: Decimal) -> Decimal:
        if step is None:
            return value
        return (value / step).to_integral_value(rounding=ROUND_DOWN) * step

    quantity = floor_quantity(notional / entry)
    # Never round a risk-capped amount upward; when exchange precision is
    # known, reduce by whole exchange increments rather than Decimal quanta.
    if quantity * loss_per_unit > risk_budget:
        quantity = (
            floor_quantity(risk_budget / loss_per_unit)
            if step is not None
            else (risk_budget / loss_per_unit).next_minus()
        )
    if quantity <= ZERO:
        raise MainTradingRiskError("main_risk_budget_exceeded")
    notional = quantity * entry
    margin_required = notional / lev
    estimated_price_loss = quantity * (
        (entry_fill - stop_fill) if side == "buy" else (stop_fill - entry_fill)
    )
    entry_fee = quantity * entry_fee_per_unit
    stop_exit_fee = quantity * stop_exit_fee_per_unit
    stop_loss_total = estimated_price_loss + entry_fee + stop_exit_fee
    if stop_loss_total > risk_budget:
        quantity = (
            floor_quantity(risk_budget / loss_per_unit)
            if step is not None
            else quantity.next_minus()
        )
        if quantity <= ZERO:
            raise MainTradingRiskError("main_risk_budget_exceeded")
        notional = quantity * entry
        margin_required = notional / lev
        estimated_price_loss = quantity * (
            (entry_fill - stop_fill) if side == "buy" else (stop_fill - entry_fill)
        )
        entry_fee = quantity * entry_fee_per_unit
        stop_exit_fee = quantity * stop_exit_fee_per_unit
        stop_loss_total = estimated_price_loss + entry_fee + stop_exit_fee
    if stop_loss_total > risk_budget:
        raise MainTradingRiskError("main_risk_budget_exceeded")

    target_results = []
    for label, target in _targets(take_profit_levels, fallback_take_profit):
        if (side == "buy" and target <= entry) or (side == "sell" and target >= entry):
            continue
        target_exit = target * (ONE - exit_slippage) if side == "buy" else target * (ONE + exit_slippage)
        gross_pnl = quantity * (
            target_exit - entry_fill if side == "buy" else entry_fill - target_exit
        )
        target_exit_fee = quantity * target_exit * fee
        net_pnl = gross_pnl - entry_fee - target_exit_fee
        target_results.append({
            "label": label,
            "target_price": format(target, "f"),
            "gross_pnl_usdt": format(gross_pnl, "f"),
            "estimated_entry_fee_usdt": format(entry_fee, "f"),
            "estimated_exit_fee_usdt": format(target_exit_fee, "f"),
            "estimated_net_pnl_usdt": format(net_pnl, "f"),
            "estimated_net_return_on_margin_pct": format(
                net_pnl / margin_required * Decimal("100"), "f"
            ),
        })

    if not target_results:
        raise MainTradingRiskError("main_take_profit_levels_unavailable")

    base_currency = str(market.get("base_currency") or "").upper()
    return {
        "direction": str(direction).lower(),
        "exchange_side": side,
        "entry_price_reference": format(entry, "f"),
        "stop_loss_reference": format(stop, "f"),
        "entry_fill_estimate": format(entry_fill, "f"),
        "stop_fill_estimate": format(stop_fill, "f"),
        "leverage": float(lev),
        "risk_equity_basis_usdt": format(risk_equity, "f"),
        "risk_budget_usdt": format(risk_budget, "f"),
        "estimated_stop_loss_usdt": format(stop_loss_total, "f"),
        "estimated_risk_budget_utilization_pct": format(
            stop_loss_total / risk_budget * Decimal("100"), "f"
        ),
        "notional_usdt": format(notional, "f"),
        "margin_required_usdt": format(margin_required, "f"),
        "quantity": format(quantity, "f"),
        "quantity_currency": base_currency,
        "quantity_step": format(step, "f") if step is not None else None,
        "exchange_quantity_precision_checked": step is not None,
        "free_margin_usdt": format(free_margin, "f"),
        "committed_margin_usdt": format(committed, "f"),
        "remaining_allocation_usdt": format(remaining_allocation, "f"),
        "margin_cap_for_trade_usdt": format(margin_cap_now, "f"),
        "delegation_limit": format(delegation, "f"),
        "delegation_limit_unit": "USDT" if side == "buy" else base_currency,
        "estimated_entry_fee_usdt": format(entry_fee, "f"),
        "estimated_stop_exit_fee_usdt": format(stop_exit_fee, "f"),
        "fee_rate_per_side": format(fee, "f"),
        "configured_slippage_rate_per_side": format(configured_slippage, "f"),
        "entry_slippage_rate": format(entry_slippage, "f"),
        "exit_slippage_rate": format(exit_slippage, "f"),
        "estimated_stop_loss_margin_pct": format(
            stop_loss_total / margin_required * Decimal("100"), "f"
        ),
        "take_profit_estimates": target_results,
        "daily_loss_limit_pct": format(daily_loss_pct, "f"),
        "daily_loss_guard_checked": False,
        "order_book_checked": False,
        "exchange_quantity_precision_checked": step is not None,
        "funding_or_renewal_fee_included": False,
        "ready_for_manual_review": False,
        "execution_authorized": False,
        "live_order_submitted": False,
        "funds_reserved": False,
        "disclaimer": (
            "عمق ورود با دفتر سفارش لحظه‌ای سنجیده می‌شود و لغزش/اسپرد ورود در میانگین پرشدن لحاظ می‌شود؛ "
            "عمق خروج هنوز بررسی نشده و لغزش خروج فرضی است. دقت حجم مجاز صرافی، هزینه تمدید/فاندینگ "
            "و زیان تحقق‌یافته روزانه نیز در این پیش‌نمایش نهایی نشده‌اند. این خروجی مجوز سفارش نیست."
        ),
    }
