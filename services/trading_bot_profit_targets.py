"""Shared take-profit ladder policy and gross reward calculations."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

TP_FRACTIONS = (
    Decimal("0.5"),
    Decimal("0.3"),
    Decimal("0.2"),
)


def weighted_gross_rr(candidate: dict[str, Any]) -> Decimal | None:
    """Return the volume-weighted gross R:R implied by the configured TP ladder."""
    try:
        direction = str(candidate.get("direction") or "").strip().lower()
        entry = Decimal(str(candidate.get("price")))
        stop = Decimal(str(candidate.get("stop_loss")))
        levels = candidate.get("take_profit_levels")
        if (
            direction not in {"long", "short"}
            or not entry.is_finite()
            or not stop.is_finite()
            or entry <= 0
            or stop <= 0
            or not isinstance(levels, dict)
        ):
            return None
        targets = tuple(Decimal(str(levels[key])) for key in ("tp1", "tp2", "tp3"))
        if any(not target.is_finite() or target <= 0 for target in targets):
            return None
        if direction == "long":
            if not stop < entry < targets[0] < targets[1] < targets[2]:
                return None
        elif not targets[2] < targets[1] < targets[0] < entry < stop:
            return None
        risk = abs(entry - stop)
        weighted_reward = sum(
            (abs(target - entry) * fraction for target, fraction in zip(targets, TP_FRACTIONS)),
            Decimal("0"),
        )
        return weighted_reward / risk if risk > 0 else None
    except (InvalidOperation, KeyError, TypeError, ValueError, ZeroDivisionError):
        return None



def weighted_net_rr(
    *,
    entry_price: Any,
    stop_loss: Any,
    direction: str,
    take_profit_levels: Any,
    fee_rate: Any,
    entry_slippage_rate: Any = "0",
    exit_slippage_rate: Any = "0",
) -> Decimal | None:
    """Calculate TP-ladder reward/risk after fees and adverse market-exit slippage."""
    try:
        side = str(direction or "").strip().lower()
        entry = Decimal(str(entry_price))
        stop = Decimal(str(stop_loss))
        fee = Decimal(str(fee_rate))
        entry_slippage = Decimal(str(entry_slippage_rate))
        exit_slippage = Decimal(str(exit_slippage_rate))
        levels = tuple(
            (Decimal(str(price)), Decimal(str(fraction)))
            for price, fraction in take_profit_levels
        )
        if (
            side not in {"long", "short"}
            or not entry.is_finite() or not stop.is_finite()
            or not fee.is_finite() or not entry_slippage.is_finite()
            or not exit_slippage.is_finite()
            or entry <= 0 or stop <= 0
            or fee < 0 or fee >= 1
            or entry_slippage < 0 or entry_slippage >= 1
            or exit_slippage < 0 or exit_slippage >= 1
            or len(levels) != len(TP_FRACTIONS)
            or any(not price.is_finite() or price <= 0 for price, _ in levels)
            or any(fraction != expected for (_, fraction), expected in zip(levels, TP_FRACTIONS))
        ):
            return None
        entry_fill = entry * (
            Decimal("1") + entry_slippage
            if side == "long"
            else Decimal("1") - entry_slippage
        )
        stop_fill = stop * (
            Decimal("1") - exit_slippage
            if side == "long"
            else Decimal("1") + exit_slippage
        )
        if entry_fill <= 0 or stop_fill <= 0:
            return None
        if side == "long":
            if not stop_fill < entry_fill < levels[0][0] < levels[1][0] < levels[2][0]:
                return None
            stop_gross_loss = entry_fill - stop_fill
            sign = Decimal("1")
        else:
            if not levels[2][0] < levels[1][0] < levels[0][0] < entry_fill < stop_fill:
                return None
            stop_gross_loss = stop_fill - entry_fill
            sign = Decimal("-1")
        entry_fee = entry_fill * fee
        stop_exit_fee = stop_fill * fee
        risk_cost = stop_gross_loss + entry_fee + stop_exit_fee
        if risk_cost <= 0:
            return None
        weighted_reward = Decimal("0")
        for (target, fraction), _expected in zip(levels, TP_FRACTIONS):
            # TP exits are modeled as resting limit fills in the engine, so
            # configured market-exit slippage applies to the stop side only.
            target_fill = target
            gross_reward = (target_fill - entry_fill) * sign
            exit_fee = target_fill * fee
            net_reward = gross_reward - entry_fee - exit_fee
            if net_reward <= 0:
                return None
            weighted_reward += fraction * net_reward
        return weighted_reward / risk_cost
    except (InvalidOperation, TypeError, ValueError, ZeroDivisionError):
        return None
