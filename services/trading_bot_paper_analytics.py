"""Read-only performance analytics for persisted paper-trading sessions.

All PnL figures come from simulated positions, never exchange balances or signals.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable


def _decimal(value: Any) -> Decimal:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return Decimal("0")
    return number if number.is_finite() else Decimal("0")


def _stamp(row: Any):
    return getattr(row, "closed_at", None) or getattr(row, "updated_at", None) or getattr(row, "opened_at", None)


def build_paper_performance_report(
    positions: Iterable[Any],
    fills: Iterable[Any],
    *,
    initial_equity: Any,
    realized_pnl: Any,
    unrealized_pnl: Any,
    current_equity: Any,
    period_days: int = 30,
    period_start: datetime | None = None,
    period_end: datetime | None = None,
) -> dict[str, Any]:
    """Build bounded, deterministic metrics from already tenant-scoped rows."""
    rows = list(positions)
    fill_rows = list(fills)
    closed = sorted(
        (row for row in rows if getattr(row, "status", None) == "closed"),
        key=lambda row: (_stamp(row) is None, _stamp(row)),
    )
    open_rows = [row for row in rows if getattr(row, "status", None) == "open"]
    pnls = [_decimal(getattr(row, "realized_pnl", "0")) for row in closed]
    wins = [value for value in pnls if value > 0]
    losses = [value for value in pnls if value < 0]
    net_closed = sum(pnls, Decimal("0"))
    gross_wins = sum(wins, Decimal("0"))
    gross_losses = abs(sum(losses, Decimal("0")))
    profit_factor = (gross_wins / gross_losses) if gross_losses else None

    starting = _decimal(initial_equity)
    curve = starting
    peak = starting
    max_drawdown = Decimal("0")
    max_drawdown_pct = Decimal("0")
    for pnl in pnls:
        curve += pnl
        peak = max(peak, curve)
        drawdown = peak - curve
        max_drawdown = max(max_drawdown, drawdown)
        if peak > 0:
            max_drawdown_pct = max(max_drawdown_pct, drawdown / peak * Decimal("100"))

    fees = sum((_decimal(getattr(row, "fee", "0")) for row in fill_rows), Decimal("0"))
    slippage = sum((_decimal(getattr(row, "slippage", "0")) for row in fill_rows), Decimal("0"))
    trade_count = len(closed)
    return {
        "scope": "paper_trading_only",
        "period_days": period_days,
        "period_start": period_start.isoformat() if period_start is not None else None,
        "period_end": period_end.isoformat() if period_end is not None else None,
        "closed_trades": trade_count,
        "open_positions": len(open_rows),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate_pct": str((Decimal(len(wins)) / Decimal(trade_count) * 100).quantize(Decimal("0.01"))) if trade_count else None,
        "net_closed_pnl": str(net_closed),
        "expectancy_per_closed_trade": str((net_closed / Decimal(trade_count)).quantize(Decimal("0.00000001"))) if trade_count else None,
        "profit_factor": str(profit_factor.quantize(Decimal("0.0001"))) if profit_factor is not None else None,
        "max_drawdown_usdt": str(max_drawdown),
        "max_drawdown_pct": str(max_drawdown_pct.quantize(Decimal("0.01"))),
        "initial_equity": str(_decimal(initial_equity)),
        "current_equity": str(_decimal(current_equity)),
        "realized_pnl": str(_decimal(realized_pnl)),
        "unrealized_pnl": str(_decimal(unrealized_pnl)),
        "simulated_fill_fees": str(fees),
        "simulated_fill_slippage": str(slippage),
        "sample_complete": len(rows) < 5000,
        "caveats": [
            "Metrics describe persisted paper positions only.",
            "Drawdown is reconstructed from closed-trade realized PnL; it is not an intratrade equity curve.",
            "Profit factor is unavailable until at least one losing closed trade exists.",
            "Paper results are not verified signal statistics or real trading performance.",
        ],
        "execution_authorized": False,
    }
