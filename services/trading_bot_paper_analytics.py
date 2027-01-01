"""Read-only performance analytics for persisted paper-trading sessions.

All PnL figures come from simulated positions, never exchange balances or signals.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable


def _stamp(row: Any):
    return getattr(row, "closed_at", None) or getattr(row, "updated_at", None) or getattr(row, "opened_at", None)


def _as_utc_datetime(value: Any) -> datetime | None:
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _strict_decimal(value: Any) -> Decimal | None:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return number if number.is_finite() else None


def _sum_fill_costs(rows: list[Any], field: str) -> Decimal | None:
    total = Decimal("0")
    for row in rows:
        value = _strict_decimal(getattr(row, field, None))
        if value is None or value < 0:
            return None
        total += value
    return total



def _format_decimal(value: Decimal | None) -> str | None:
    return format(value.normalize(), "f") if value is not None else None


def _trade_group_metrics(values: list[Decimal]) -> dict[str, Any]:
    wins = [value for value in values if value > 0]
    losses = [value for value in values if value < 0]
    net = sum(values, Decimal("0"))
    gross_profit = sum(wins, Decimal("0"))
    gross_loss = abs(sum(losses, Decimal("0")))
    avg_win = gross_profit / len(wins) if wins else None
    avg_loss_abs = gross_loss / len(losses) if losses else None
    ratio = avg_win / avg_loss_abs if avg_win is not None and avg_loss_abs else None
    profit_factor = gross_profit / gross_loss if gross_loss else None
    count = len(values)
    return {
        "trades": count,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate_pct": str((Decimal(len(wins)) / Decimal(count) * 100).quantize(Decimal("0.01"))) if count else None,
        "net_pnl_usdt": _format_decimal(net),
        "avg_pnl_usdt": _format_decimal(net / count) if count else None,
        "gross_profit_usdt": _format_decimal(gross_profit),
        "gross_loss_usdt": _format_decimal(gross_loss),
        "avg_win_usdt": _format_decimal(avg_win),
        "avg_loss_usdt_abs": _format_decimal(avg_loss_abs),
        "avg_win_to_loss_ratio": str(ratio.quantize(Decimal("0.0001"))) if ratio is not None else None,
        "profit_factor": str(profit_factor.quantize(Decimal("0.0001"))) if profit_factor is not None else None,
    }


def _trade_breakdown(details: list[dict[str, Any]], dimension: str) -> dict[str, dict[str, Any]]:
    grouped: dict[str, list[Decimal]] = {}
    for item in details:
        key = str(item.get(dimension) or "unknown")
        grouped.setdefault(key, []).append(item["net_pnl"])
    return {key: _trade_group_metrics(grouped[key]) for key in sorted(grouped)}



def build_paper_performance_report(
    positions: Iterable[Any],
    fills: Iterable[Any],
    *,
    initial_equity: Any,
    realized_pnl: Any,  # Kept only for backward compatibility with callers; report output "realized_pnl" is reconstructed from fills.
    unrealized_pnl: Any,
    current_equity: Any,
    open_equity_contribution: Any | None = None,
    open_equity_contribution_complete: bool = True,
    period_days: int = 30,
    period_start: datetime | None = None,
    period_end: datetime | None = None,
) -> dict[str, Any]:
    """Build bounded, deterministic metrics from already tenant-scoped rows.

    open_equity_contribution is the full net contribution of open positions
    to account equity (including any partial realized PnL). It must not be
    replaced by the gross mark-to-market PnL column.
    """
    rows = list(positions)
    fill_rows = list(fills)
    closed = sorted(
        (row for row in rows if getattr(row, "status", None) == "closed"),
        key=lambda row: (_stamp(row) is None, _stamp(row), getattr(row, "id", 0) or 0),
    )
    open_rows = [row for row in rows if getattr(row, "status", None) == "open"]
    period_boundary_complete = True
    period_boundary_trade_count = 0
    period_start_utc = _as_utc_datetime(period_start)
    period_end_utc = _as_utc_datetime(period_end)
    if period_start is not None:
        if period_start_utc is None or period_end_utc is None:
            period_boundary_complete = False
        else:
            for position in [*closed, *open_rows]:
                opened_at = _as_utc_datetime(getattr(position, "opened_at", None))
                closed_at = _as_utc_datetime(getattr(position, "closed_at", None))
                if opened_at is None:
                    period_boundary_complete = False
                    continue
                if getattr(position, "status", None) == "open":
                    if opened_at < period_start_utc:
                        period_boundary_complete = False
                    continue
                if closed_at is None or closed_at > period_end_utc:
                    period_boundary_complete = False
                    continue
                if opened_at < period_start_utc <= closed_at:
                    period_boundary_trade_count += 1
                    period_boundary_complete = False
    period_fill_rows: list[Any] = []
    period_fill_timestamps_complete = True
    if period_start is None:
        period_fill_rows = fill_rows
    elif period_start_utc is not None and period_end_utc is not None:
        for fill in fill_rows:
            fill_at = _as_utc_datetime(getattr(fill, "created_at", None))
            if fill_at is None:
                period_fill_timestamps_complete = False
                continue
            if period_start_utc <= fill_at <= period_end_utc:
                period_fill_rows.append(fill)
    else:
        period_fill_timestamps_complete = False
    fills_by_position: dict[Any, list[Any]] = {}
    for fill in fill_rows:
        position_id = getattr(fill, "position_id", None)
        if position_id is not None:
            fills_by_position.setdefault(position_id, []).append(fill)

    open_fill_data_complete = True
    for position in open_rows:
        position_id = getattr(position, "id", None)
        position_fills = fills_by_position.get(position_id, [])
        if not position_fills:
            open_fill_data_complete = False
            continue
        entry_quantity = Decimal("0")
        exited_quantity = Decimal("0")
        for fill in position_fills:
            price = _strict_decimal(getattr(fill, "price", None))
            quantity = _strict_decimal(getattr(fill, "quantity", None))
            fee = _strict_decimal(getattr(fill, "fee", None))
            reason = getattr(fill, "reason", None)
            if (
                price is None or quantity is None or fee is None
                or price <= 0 or quantity <= 0 or fee < 0
                or reason not in {"entry", "manual_close", "expired", "stop_loss", "take_profit"}
            ):
                open_fill_data_complete = False
                break
            if reason == "entry":
                entry_quantity += quantity
            else:
                exited_quantity += quantity
        try:
            raw_state = json.loads(getattr(position, "state_json", None) or "{}")
            expected_quantity = _strict_decimal(raw_state.get("quantity"))
            remaining_quantity = _strict_decimal(raw_state.get("remaining_quantity"))
            if (
                expected_quantity is None or expected_quantity <= 0
                or abs(entry_quantity - expected_quantity) > Decimal("0.00000001")
                or remaining_quantity is None or remaining_quantity <= 0
                or abs(entry_quantity - exited_quantity - remaining_quantity) > Decimal("0.00000001")
            ):
                open_fill_data_complete = False
        except (TypeError, ValueError, AttributeError):
            open_fill_data_complete = False

    pnls: list[Decimal] = []
    audited_trade_details: list[dict[str, Any]] = []
    reconstructed_count = 0
    unresolved_count = 0
    mismatched_count = 0
    renewal_fees_total = Decimal("0")
    renewal_scope_complete = True
    renewal_fees_by_position: dict[Any, Decimal] = {}
    for position in rows:
        try:
            raw_state = getattr(position, "state_json", None)
            if raw_state:
                state = json.loads(raw_state)
                if not isinstance(state, dict) or "renewal_fees" not in state:
                    raise ValueError("renewal_fee_scope_unknown")
                cost_snapshot = state.get("cost_profile_snapshot")
                if cost_snapshot is not None and (
                    not isinstance(cost_snapshot, dict)
                    or cost_snapshot.get("renewal_fee_model") != "verified"
                ):
                    renewal_scope_complete = False
                renewal_fee = Decimal(str(state["renewal_fees"]))
            elif getattr(position, "id", None) is None:
                # Compatibility for synthetic/legacy rows without persisted identity.
                renewal_fee = Decimal("0")
            else:
                raise ValueError("renewal_fee_scope_unknown")
            if not renewal_fee.is_finite() or renewal_fee < 0:
                raise InvalidOperation
            renewal_fees_total += renewal_fee
            position_id = getattr(position, "id", None)
            if position_id is not None:
                renewal_fees_by_position[position_id] = renewal_fee
        except (TypeError, ValueError, InvalidOperation, json.JSONDecodeError):
            renewal_scope_complete = False

    for position in closed:
        position_fills = fills_by_position.get(getattr(position, "id", None), [])
        entry_qty = Decimal("0")
        entry_notional = Decimal("0")
        exit_qty = Decimal("0")
        gross = Decimal("0")
        fees_for_position = Decimal("0")
        complete = bool(position_fills)
        parsed_fills = []
        for fill in position_fills:
            try:
                price = Decimal(str(fill.price))
                quantity = Decimal(str(fill.quantity))
                fee = Decimal(str(fill.fee))
                if not all(value.is_finite() for value in (price, quantity, fee)) or price <= 0 or quantity <= 0 or fee < 0:
                    complete = False
                    break
                parsed_fills.append((fill, price, quantity, fee))
                fees_for_position += fee
                if fill.reason == "entry":
                    entry_qty += quantity
                    entry_notional += price * quantity
                elif fill.reason in {"manual_close", "expired", "stop_loss", "take_profit"}:
                    exit_qty += quantity
                else:
                    # Unknown fill reasons cannot be treated as realized exits.
                    complete = False
                    break
            except (AttributeError, InvalidOperation, TypeError, ValueError):
                complete = False
                break

        side = getattr(position, "side", None)
        try:
            state = json.loads(getattr(position, "state_json", None) or "{}")
            expected_quantity = _strict_decimal(state.get("quantity"))
            remaining_quantity = _strict_decimal(state.get("remaining_quantity"))
            state_quantity_complete = (
                expected_quantity is not None and expected_quantity > 0
                and remaining_quantity is not None and remaining_quantity == 0
                and abs(entry_qty - expected_quantity) <= Decimal("0.00000001")
            )
        except (TypeError, ValueError, AttributeError):
            state_quantity_complete = False
        if (
            complete and state_quantity_complete and entry_qty > 0
            and abs(entry_qty - exit_qty) <= Decimal("0.00000001")
            and side in ("long", "short")
        ):
            avg_entry = entry_notional / entry_qty
            direction = Decimal("1") if side == "long" else Decimal("-1")
            for fill, price, quantity, fee in parsed_fills:
                if fill.reason in {"manual_close", "expired", "stop_loss", "take_profit"}:
                    gross += (price - avg_entry) * quantity * direction
            # Fill fees already include entry-fee allocation and exit fees.
            # Fill prices already include simulated slippage, so no extra
            # slippage deduction is applied here. Renewal is outside this scope.
            reconstructed_net = gross - fees_for_position
            try:
                stored_net_excluding_renewal = (
                    Decimal(str(getattr(position, "realized_pnl")))
                    + renewal_fees_by_position[getattr(position, "id", None)]
                )
                if (
                    not stored_net_excluding_renewal.is_finite()
                    or abs(reconstructed_net - stored_net_excluding_renewal) > Decimal("0.00000001")
                ):
                    mismatched_count += 1
                    unresolved_count += 1
                    continue
            except (KeyError, AttributeError, InvalidOperation, TypeError, ValueError):
                unresolved_count += 1
                continue
            pnls.append(reconstructed_net)
            raw_exit_reasons = sorted({
                str(fill.reason)
                for fill, _price, _quantity, _fee in parsed_fills
                if fill.reason in {"manual_close", "expired", "stop_loss", "take_profit"}
            })
            try:
                strategy_name = str(state.get("strategy") or "unknown")
            except Exception:
                strategy_name = "unknown"
            audited_trade_details.append({
                "net_pnl": reconstructed_net,
                "symbol": str(getattr(position, "symbol", None) or "unknown").upper(),
                "timeframe": str(getattr(position, "timeframe", None) or "unknown"),
                "direction": str(side),
                "strategy": strategy_name,
                "exit_reason": raw_exit_reasons[0] if len(raw_exit_reasons) == 1 else (
                    "mixed" if raw_exit_reasons else "unknown"
                ),
            })
            reconstructed_count += 1
            continue

        # A closed database row without complete, quantity-matched fills is
        # never classified as a win or loss from its stored PnL alone.
        unresolved_count += 1

    wins = [value for value in pnls if value > 0]
    losses = [value for value in pnls if value < 0]
    breakevens = [value for value in pnls if value == 0]
    net_closed = sum(pnls, Decimal("0"))
    gross_wins = sum(wins, Decimal("0"))
    gross_losses = abs(sum(losses, Decimal("0")))
    profit_factor = (gross_wins / gross_losses) if gross_losses else None
    # The period baseline must use the same reconstructed PnL scope as
    # the curve. Stored realized PnL may include renewal charges or legacy
    # adjustments and must not be mixed into this calculation.
    initial_equity_value = _strict_decimal(initial_equity)
    current_equity_value = _strict_decimal(current_equity)
    unrealized_equity_value = _strict_decimal(unrealized_pnl)
    open_equity_value = (
        _strict_decimal(open_equity_contribution)
        if open_equity_contribution_complete and open_equity_contribution is not None
        else None
    )
    period_equity_scope_complete = period_boundary_complete and open_equity_contribution_complete
    period_start_equity = (
        current_equity_value - net_closed - open_equity_value
        if period_equity_scope_complete and current_equity_value is not None and open_equity_value is not None
        else None
    )
    sample_complete = len(rows) < 5000 and len(fill_rows) < 20000
    period_return_available = (
        period_start is not None and bool(pnls) and unresolved_count == 0
        and sample_complete and renewal_scope_complete and renewal_fees_total == 0
        and period_equity_scope_complete
        and period_start_equity is not None
        and period_start_equity.is_finite() and period_start_equity > 0
    )
    # Drawdown is a closed-trade sequence metric, not an intratrade equity
    # curve. With an explicit report window it requires a reconstructable
    # period baseline; without one, use the supplied starting account equity
    # as the baseline for the complete supplied history. In both cases, never
    # infer drawdown from incomplete trades, renewal costs, or open-fill gaps.
    drawdown_baseline = (
        period_start_equity if period_start is not None else initial_equity_value
    )
    drawdown_scope_complete = (
        bool(pnls) and unresolved_count == 0 and sample_complete
        and renewal_scope_complete and renewal_fees_total == 0
        and open_fill_data_complete
        and drawdown_baseline is not None
        and drawdown_baseline.is_finite() and drawdown_baseline > 0
        and (period_start is None or period_return_available)
    )
    drawdown_available = drawdown_scope_complete
    max_drawdown = Decimal("0") if drawdown_available else None
    max_drawdown_pct = Decimal("0") if drawdown_available else None
    if drawdown_available:
        curve = drawdown_baseline
        peak = drawdown_baseline
        for pnl in pnls:
            curve += pnl
            peak = max(peak, curve)
            drawdown = peak - curve
            max_drawdown = max(max_drawdown, drawdown)
            if peak > 0:
                max_drawdown_pct = max(max_drawdown_pct, drawdown / peak * Decimal("100"))

    costs_complete = (
        sample_complete and unresolved_count == 0 and open_fill_data_complete
        and period_fill_timestamps_complete
    )
    fees = _sum_fill_costs(period_fill_rows, "fee") if costs_complete else None
    slippage = _sum_fill_costs(period_fill_rows, "slippage") if costs_complete else None
    trade_count = len(pnls)
    avg_win = sum(wins, Decimal("0")) / len(wins) if wins else None
    avg_loss_abs = abs(sum(losses, Decimal("0"))) / len(losses) if losses else None
    avg_win_loss_ratio = (
        avg_win / avg_loss_abs
        if avg_win is not None and avg_loss_abs is not None and avg_loss_abs > 0
        else None
    )
    return {
        "scope": "paper_trading_only",
        "period_days": period_days,
        "period_start": period_start.isoformat() if period_start is not None else None,
        "period_end": period_end.isoformat() if period_end is not None else None,
        "closed_trades": len(closed),
        "auditable_closed_trades": reconstructed_count,
        "unreconciled_closed_trades": unresolved_count,
        "mismatched_closed_trades": mismatched_count,
        "open_positions": len(open_rows),
        "open_fill_data_complete": open_fill_data_complete,
        "wins": len(wins),
        "losses": len(losses),
        "breakeven_trades": len(breakevens),
        "win_rate_pct": str((Decimal(len(wins)) / Decimal(trade_count) * 100).quantize(Decimal("0.01"))) if trade_count else None,
        "gross_profit_usdt": _format_decimal(gross_wins),
        "gross_loss_usdt": _format_decimal(gross_losses),
        "avg_win_usdt": _format_decimal(avg_win),
        "avg_loss_usdt_abs": _format_decimal(avg_loss_abs),
        "avg_win_to_loss_ratio": str(avg_win_loss_ratio.quantize(Decimal("0.0001"))) if avg_win_loss_ratio is not None else None,
        "breakdown_by_symbol": _trade_breakdown(audited_trade_details, "symbol"),
        "breakdown_by_timeframe": _trade_breakdown(audited_trade_details, "timeframe"),
        "breakdown_by_direction": _trade_breakdown(audited_trade_details, "direction"),
        "breakdown_by_strategy": _trade_breakdown(audited_trade_details, "strategy"),
        "breakdown_by_exit_reason": _trade_breakdown(audited_trade_details, "exit_reason"),
        "net_closed_pnl": format(net_closed.normalize(), "f"),
        "expectancy_per_closed_trade": str((net_closed / Decimal(trade_count)).quantize(Decimal("0.00000001"))) if trade_count else None,
        "profit_factor": str(profit_factor.quantize(Decimal("0.0001"))) if profit_factor is not None else None,
        "max_drawdown_usdt": format(max_drawdown.normalize(), "f") if max_drawdown is not None else None,
        "max_drawdown_pct": str(max_drawdown_pct.quantize(Decimal("0.01"))) if max_drawdown_pct is not None else None,
        "period_return_available": period_return_available,
        "period_start_equity": str(period_start_equity) if period_return_available else None,
        "drawdown_available": drawdown_available,
        "period_boundary_complete": period_boundary_complete,
        "period_boundary_trade_count": period_boundary_trade_count,
        "period_fill_count": len(period_fill_rows),
        "period_costs_complete": costs_complete,
        "simulated_fill_cost_scope": "report_period" if period_start is not None else "all_supplied_fills",
        "closed_trade_pnl_scope": (
            "full_lifecycle_of_positions_closed_in_period_excluding_renewal"
            if period_start is not None else "all_supplied_closed_positions_excluding_renewal"
        ),
        "renewal_fees_detected": str(renewal_fees_total) if renewal_scope_complete else None,
        "renewal_fee_scope_complete": renewal_scope_complete,
        "initial_equity": str(initial_equity_value) if initial_equity_value is not None else None,
        "current_equity": str(current_equity_value) if current_equity_value is not None else None,
        "realized_pnl": format(net_closed.normalize(), "f"),
        "realized_pnl_scope": "reconstructed_simulated_fills_excluding_renewal",
        "unrealized_pnl": str(unrealized_equity_value) if unrealized_equity_value is not None else None,
        "net_open_equity_pnl": str(open_equity_value) if open_equity_value is not None else None,
        "open_equity_contribution": str(open_equity_value) if open_equity_value is not None else None,
        "account_values_complete": (
            initial_equity_value is not None
            and current_equity_value is not None
            and unrealized_equity_value is not None
        ),
        "simulated_fill_fees": str(fees) if fees is not None else None,
        "simulated_fill_slippage": str(slippage) if slippage is not None else None,
        "sample_complete": sample_complete,
        "caveats": [
            "Closed-trade wins, losses, expectancy and profit factor use reconstructed simulated fills and exclude renewal fees.",
            "Closed positions without complete fills or with a mismatch against stored PnL (after renewal normalization) are excluded from win/loss metrics.",
            "Metrics describe persisted paper positions only.",
            "Closed-trade PnL is the full lifecycle result of positions closed during the report window; it is not prorated by entry date.",
            "When a position crosses the report start boundary, return and drawdown are withheld because boundary equity cannot be reconstructed without a snapshot.",
            "Drawdown is calculated from the ordered results of closed, reconciled trades only; it is not an intratrade equity curve.",
            "Closed-trade return uses reconciled closed-trade PnL divided by reconstructed period-start equity; it is separate from total account return.",
            "Drawdown additionally requires complete open-position fill coverage; return can remain available when only that drawdown-specific coverage is incomplete.",
            "When closed-trade fills are incomplete, the sample is truncated, renewal charges are present or unknown, or equity inputs are invalid, return is withheld. Drawdown is also withheld when open-position fill coverage is incomplete.",
            "Fee and slippage totals include only fills timestamped inside the report window and are withheld if fill timestamps or cost data are incomplete.",
            "Profit factor is unavailable until at least one losing closed trade exists.",
            "Drawdown is unavailable when there are no reconciled closed trades.",
            "Paper results are not verified signal statistics or real trading performance.",
        ],
        "execution_authorized": False,
    }
