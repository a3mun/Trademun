"""Daily realized-loss accounting from Nobitex's settled USDT margin positions."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any


class MainDailyLossError(ValueError):
    """Fail-closed daily realized-loss calculation error."""


def _decimal(value: Any, code: str) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise MainDailyLossError(code)
    try:
        result = Decimal(str(value).replace("−", "-"))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise MainDailyLossError(code) from exc
    if not result.is_finite():
        raise MainDailyLossError(code)
    return result


def _timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise MainDailyLossError("daily_position_close_time_unavailable")
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        result = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise MainDailyLossError("daily_position_close_time_invalid") from exc
    if result.tzinfo is None or result.utcoffset() is None:
        raise MainDailyLossError("daily_position_close_time_invalid")
    return result.astimezone(timezone.utc)


def calculate_daily_realized_loss(
    *,
    past_positions_payload: dict[str, Any],
    allocation_usdt: Any,
    max_daily_loss_pct: Any,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Sum gross realized losses for settled USDT positions closed since UTC midnight."""
    if not isinstance(past_positions_payload, dict) or past_positions_payload.get("status") != "ok":
        raise MainDailyLossError("daily_positions_status_unknown")
    if past_positions_payload.get("hasNext") is True:
        raise MainDailyLossError("daily_positions_snapshot_incomplete")
    positions = past_positions_payload.get("positions")
    if not isinstance(positions, list):
        raise MainDailyLossError("daily_positions_unavailable")

    current = now or datetime.now(timezone.utc)
    if not isinstance(current, datetime) or current.tzinfo is None or current.utcoffset() is None:
        raise MainDailyLossError("daily_loss_clock_unavailable")
    current = current.astimezone(timezone.utc)
    day_start = current.replace(hour=0, minute=0, second=0, microsecond=0)

    allocation = _decimal(allocation_usdt, "daily_loss_allocation_invalid")
    loss_pct = _decimal(max_daily_loss_pct, "daily_loss_limit_invalid")
    if allocation <= 0 or loss_pct <= 0 or loss_pct > 100:
        raise MainDailyLossError("daily_loss_limit_invalid")
    limit = allocation * loss_pct / Decimal("100")

    realized_loss = Decimal("0")
    closed_today = 0
    losing_positions = 0
    for position in positions:
        if not isinstance(position, dict):
            raise MainDailyLossError("daily_position_data_invalid")
        status = str(position.get("status") or "").strip().lower()
        if status not in {"closed", "liquidated", "expired"}:
            raise MainDailyLossError("daily_position_status_invalid")
        if str(position.get("dstCurrency") or "").strip().lower() != "usdt":
            raise MainDailyLossError("daily_position_quote_currency_invalid")
        closed_at = _timestamp(position.get("closedAt"))
        if closed_at > current:
            raise MainDailyLossError("daily_position_close_time_in_future")
        if closed_at < day_start:
            continue
        pnl = _decimal(position.get("PNL"), "daily_position_pnl_unavailable")
        closed_today += 1
        if pnl < 0:
            realized_loss += -pnl
            losing_positions += 1

    remaining = max(Decimal("0"), limit - realized_loss)
    return {
        "daily_realized_loss_usdt": format(realized_loss, "f"),
        "daily_loss_limit_usdt": format(limit, "f"),
        "daily_loss_remaining_usdt": format(remaining, "f"),
        "closed_positions_today": closed_today,
        "losing_positions_today": losing_positions,
        "daily_loss_limit_reached": realized_loss >= limit,
        "period_start_utc": day_start.isoformat(),
        "calculated_at_utc": current.isoformat(),
    }
