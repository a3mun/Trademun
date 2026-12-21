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
