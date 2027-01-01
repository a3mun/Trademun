"""Pure planning helpers for exchange-hosted main-account TP/SL OCO ladders.

No network calls or exchange mutations belong in this module.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_DOWN
from typing import Any, Iterable

ZERO = Decimal("0")
ONE = Decimal("1")
TP_FRACTIONS = (Decimal("0.5"), Decimal("0.3"), Decimal("0.2"))


class MainExecutionPlanError(ValueError):
    """Fail-closed live-order planning error code."""


def _decimal(value: Any, code: str, *, positive: bool = False) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise MainExecutionPlanError(code) from exc
    if not result.is_finite() or (positive and result <= ZERO):
        raise MainExecutionPlanError(code)
    return result


def _floor_step(value: Decimal, step: Decimal) -> Decimal:
    if step <= ZERO:
        raise MainExecutionPlanError("invalid_main_amount_step")
    return (value / step).to_integral_value(rounding=ROUND_DOWN) * step


def build_main_tp_oco_plan(
    *,
    side: str,
    position_liability: Any,
    current_price: Any,
    stop_price: Any,
    take_profit_prices: Iterable[Any],
    amount_step: Any,
    price_step: Any,
    min_notional: Any,
    stop_limit_slippage_rate: Any = "0.001",
    liability_in_order: Any = "0",
) -> list[dict[str, str]]:
    """Build 50/30/20 partial OCO close legs using the exchange liability amount.

    All three legs are intended to be registered sequentially against one
    open position. TP1 and TP2 must meet the normal exchange minimum. TP3 is
    submitted last, after the first two reserve 80%, and may use the exchange's
    final-settlement exception because it then equals all remaining liability.
    The caller must re-read liabilityInOrder after each accepted OCO pair.
    """
    normalized_side = str(side or "").strip().lower()
    if normalized_side not in {"long", "short"}:
        raise MainExecutionPlanError("invalid_main_position_side")

    liability = _decimal(position_liability, "main_position_liability_unknown", positive=True)
    reserved = _decimal(liability_in_order, "main_position_liability_in_order")
    current = _decimal(current_price, "main_current_price_unknown", positive=True)
    stop = _decimal(stop_price, "main_stop_price_invalid", positive=True)
    amount_increment = _decimal(amount_step, "invalid_main_amount_step", positive=True)
    price_increment = _decimal(price_step, "invalid_main_price_step", positive=True)
    minimum = _decimal(min_notional, "invalid_main_min_notional", positive=True)
    slippage = _decimal(stop_limit_slippage_rate, "invalid_main_stop_slippage")
    if reserved < ZERO or reserved >= liability:
        raise MainExecutionPlanError("main_position_liability_unavailable")
    if not ZERO <= slippage <= Decimal("0.05"):
        raise MainExecutionPlanError("invalid_main_stop_slippage")

    targets = tuple(_decimal(value, "main_take_profit_price_invalid", positive=True) for value in take_profit_prices)
    if len(targets) != 3:
        raise MainExecutionPlanError("main_three_take_profit_targets_required")

    available = liability - reserved
    if reserved != ZERO:
        # The ladder must be reconciled from the current exchange position first.
        raise MainExecutionPlanError("main_position_has_existing_close_orders")

    def on_step(value: Decimal, step: Decimal) -> bool:
        return value % step == ZERO

    if not on_step(stop, price_increment) or any(
        not on_step(target, price_increment) for target in targets
    ):
        raise MainExecutionPlanError("main_oco_price_step_invalid")
    if normalized_side == "long":
        if not (targets[0] > current and targets[1] > targets[0] and targets[2] > targets[1] > current):
            raise MainExecutionPlanError("main_long_take_profit_order_invalid")
        if not stop < current:
            raise MainExecutionPlanError("main_long_stop_price_invalid")
        stop_limit = _floor_step(stop * (ONE - slippage), price_increment)
        if stop_limit >= stop:
            stop_limit = stop - price_increment
        if not ZERO < stop_limit < stop < current:
            raise MainExecutionPlanError("main_long_stop_limit_order_invalid")
    else:
        if not (targets[0] < current and targets[1] < targets[0] and targets[2] < targets[1] < current):
            raise MainExecutionPlanError("main_short_take_profit_order_invalid")
        if not stop > current:
            raise MainExecutionPlanError("main_short_stop_price_invalid")
        stop_limit = _floor_step(stop * (ONE + slippage), price_increment)
        if stop_limit <= stop:
            stop_limit = stop + price_increment
        if not current < stop < stop_limit:
            raise MainExecutionPlanError("main_short_stop_limit_order_invalid")

    amounts = [
        _floor_step(available * TP_FRACTIONS[0], amount_increment),
        _floor_step(available * TP_FRACTIONS[1], amount_increment),
    ]
    amounts.append(available - amounts[0] - amounts[1])
    if any(amount <= ZERO for amount in amounts) or sum(amounts, ZERO) != available:
        raise MainExecutionPlanError("main_tp_amount_split_invalid")

    result = []
    for index, (target, fraction, amount) in enumerate(zip(targets, TP_FRACTIONS, amounts), start=1):
        # TP3 is submitted last, after TP1/TP2 reserve 80%; it is then the
        # complete remaining liability and qualifies for Nobitex final-settlement
        # minimum-size exception. TP1 and TP2 must each meet the normal minimum.
        if index < 3 and amount * target < minimum:
            raise MainExecutionPlanError(f"main_tp{index}_below_exchange_minimum")
        if index == 3 and -amount.as_tuple().exponent > 10:
            raise MainExecutionPlanError("main_tp3_final_amount_precision_exceeded")
        # OCO's limit target and stop trigger must bracket the current market.
        if normalized_side == "long" and not target > current > stop > stop_limit:
            raise MainExecutionPlanError("main_long_oco_price_condition_invalid")
        if normalized_side == "short" and not target < current < stop < stop_limit:
            raise MainExecutionPlanError("main_short_oco_price_condition_invalid")
        result.append({
            "target_index": str(index),
            "fraction": format(fraction, "f"),
            "amount": format(amount, "f"),
            "is_final_remainder": "true" if index == 3 else "false",
            "price": format(target, "f"),
            "stopPrice": format(stop, "f"),
            "stopLimitPrice": format(stop_limit, "f"),
        })
    return result
