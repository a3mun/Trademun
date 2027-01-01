"""Fail-closed pre-entry guard for the paper-trading engine.

This is a policy evaluator only: it never creates positions or submits exchange orders.
Market freshness is supplied by trusted server-side adapters. Personal account delegation is not a paper-mode prerequisite.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

ZERO = Decimal("0")


class PaperEntryGuardError(ValueError):
    """Invalid paper-entry guard input."""


def _number(value: Any, field: str, *, positive: bool = False) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise PaperEntryGuardError(f"invalid_{field}") from exc
    if not result.is_finite() or (positive and result <= ZERO):
        raise PaperEntryGuardError(f"invalid_{field}")
    return result


def _strict_count(value: Any, field: str, *, minimum: int, maximum: int) -> int:
    if isinstance(value, bool):
        raise PaperEntryGuardError("invalid_count_limit")
    try:
        parsed = int(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise PaperEntryGuardError("invalid_count_limit") from exc
    if str(value).strip() not in {str(parsed), f"+{parsed}"} or not minimum <= parsed <= maximum:
        raise PaperEntryGuardError("invalid_count_limit")
    return parsed


def evaluate_paper_entry_guard(
    settings: dict[str, Any],
    *,
    initial_equity: Any,
    current_equity: Any,
    daily_start_equity: Any | None,
    committed_margin: Any,
    requested_margin: Any,
    requested_leverage: Any,
    open_positions: int,
    trades_today: int,
    has_stop_loss: bool,
    market_data_fresh: bool,
    market_enabled: bool,
    kill_switch_active: bool = False,
    max_allowed_concurrent_positions: int = 5,
    max_allowed_daily_trades: int = 20,
) -> dict[str, Any]:
    """Evaluate every known pre-entry limit; missing daily baseline blocks safely."""
    if not isinstance(settings, dict):
        raise PaperEntryGuardError("invalid_risk_settings")
    equity = _number(initial_equity, "initial_equity", positive=True)
    current = _number(current_equity, "current_equity", positive=True)
    allocation = _number(settings.get("allocation_usdt"), "allocation_usdt", positive=True)
    margin_cap = _number(settings.get("max_margin_per_trade_usdt"), "max_margin_per_trade_usdt", positive=True)
    daily_limit = _number(settings.get("max_daily_loss_pct"), "max_daily_loss_pct", positive=True)
    risk_per_trade_pct = _number(settings.get("risk_per_trade_pct", "1"), "risk_per_trade_pct", positive=True)
    requested = _number(requested_margin, "requested_margin", positive=True)
    committed = _number(committed_margin, "committed_margin")
    leverage = _number(requested_leverage, "requested_leverage", positive=True)
    max_leverage = _number(settings.get("max_leverage"), "max_leverage", positive=True)

    max_positions = _strict_count(settings.get("max_concurrent_positions"), "max_concurrent_positions", minimum=1, maximum=max(1, min(int(max_allowed_concurrent_positions), 10)))
    max_trades = _strict_count(settings.get("max_daily_trades"), "max_daily_trades", minimum=1, maximum=max(1, min(int(max_allowed_daily_trades), 20)))
    positions = _strict_count(open_positions, "open_positions", minimum=0, maximum=1000000)
    trades = _strict_count(trades_today, "trades_today", minimum=0, maximum=1000000)
    if committed < ZERO:
        raise PaperEntryGuardError("invalid_committed_margin")
    if allocation > equity:
        raise PaperEntryGuardError("allocation_exceeds_paper_equity")
    if (
        margin_cap > allocation
        or daily_limit < Decimal("0.5")
        or daily_limit > Decimal("10")
        or max_leverage * Decimal("2") != (max_leverage * Decimal("2")).to_integral_value()
        or max_leverage > Decimal("10")
        or not Decimal("0.1") <= risk_per_trade_pct <= Decimal("2")
        or risk_per_trade_pct * Decimal(max_positions) > daily_limit
    ):
        raise PaperEntryGuardError("invalid_risk_settings")
    if leverage * Decimal("2") != (leverage * Decimal("2")).to_integral_value() or not Decimal("1") <= leverage <= Decimal("10"):
        raise PaperEntryGuardError("invalid_requested_leverage")
    if leverage > Decimal("5.5") and (
        settings.get("risk_profile") != "high_leverage"
        or settings.get("risk_acknowledged") is not True
    ):
        raise PaperEntryGuardError("high_leverage_acknowledgement_required")

    checks: list[dict[str, Any]] = []

    def add(name: str, passed: bool, reason: str) -> None:
        checks.append({"name": name, "passed": bool(passed), "reason": None if passed else reason})

    add("session_equity", current > ZERO, "paper_equity_unavailable")
    add("allocation", committed + requested <= allocation, "paper_allocation_exceeded")
    add("available_equity", committed + requested <= current, "paper_equity_insufficient")
    add("per_trade_margin", requested <= margin_cap, "per_trade_margin_exceeded")
    add("concurrent_positions", positions < max_positions, "concurrent_position_limit_reached")
    add("daily_trade_limit", trades < max_trades, "daily_trade_limit_reached")
    add("leverage", leverage <= max_leverage, "requested_leverage_exceeds_user_limit")
    add("stop_loss", has_stop_loss is True, "mandatory_stop_loss_missing")
    add("market_data", market_data_fresh is True, "market_data_not_fresh")
    add("market_status", market_enabled is True, "market_not_enabled")
    add("kill_switch", kill_switch_active is False, "paper_entry_kill_switch_active")

    daily_loss_pct: Decimal | None = None
    if daily_start_equity is None:
        add("daily_loss_limit", False, "daily_loss_baseline_unavailable")
    else:
        daily_start = _number(daily_start_equity, "daily_start_equity", positive=True)
        daily_loss_pct = max(ZERO, (daily_start - current) / daily_start * Decimal("100"))
        # Reserve one full per-trade risk budget for every currently open
        # position plus the proposed entry. This intentionally conservative
        # projection prevents realized/intraday drawdown from consuming the
        # same daily-loss budget already reserved for open exposure.
        projected_open_risk_pct = risk_per_trade_pct * Decimal(positions + 1)
        projected_daily_risk_pct = daily_loss_pct + projected_open_risk_pct
        add(
            "daily_loss_limit",
            daily_loss_pct < daily_limit and projected_daily_risk_pct <= daily_limit,
            "daily_loss_limit_reached",
        )

    blocked = [item["reason"] for item in checks if not item["passed"]]
    return {
        "paper_entry_gate_passed": not blocked,
        "blocked_reasons": blocked,
        "checks": checks,
        "committed_margin_usdt": format(committed, "f"),
        "remaining_allocation_usdt": format(max(ZERO, allocation - committed), "f"),
        "daily_loss_pct": format(daily_loss_pct.normalize(), "f") if daily_loss_pct is not None else None,
        "initial_equity_usdt": format(equity, "f"),
        "execution_authorized": False,
        "position_created": False,
    }
