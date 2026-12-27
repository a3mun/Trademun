"""Read-only, fail-closed account preflight for main-account trade review.

This module does not submit, reserve, amend, or cancel exchange orders.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from services.trading_bot_market_calendar import is_traditional_market_closed
from services.trading_bot_main_daily_loss import MainDailyLossError, calculate_daily_realized_loss


class MainAccountPreflightError(ValueError):
    """Safe preflight validation error code."""


def _decimal(value: Any, code: str, *, positive: bool = False) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise MainAccountPreflightError(code) from exc
    if not result.is_finite() or (positive and result <= 0):
        raise MainAccountPreflightError(code)
    return result


def build_main_account_preflight(
    *,
    market: dict[str, Any],
    direction: str,
    leverage: Any,
    settings: dict[str, Any],
    margin_wallet_payload: dict[str, Any],
    positions_payload: dict[str, Any],
    past_positions_payload: dict[str, Any],
    delegation_payload: dict[str, Any],
    open_margin_orders: Any,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Evaluate live account constraints without authorizing an order."""
    side = {"long": "buy", "short": "sell"}.get(str(direction).lower())
    if side is None:
        raise MainAccountPreflightError("invalid_main_direction")

    symbol = str(market.get("symbol") or "").upper()
    if not symbol or symbol not in settings.get("symbols", []):
        raise MainAccountPreflightError("main_symbol_not_selected")
    if settings.get("direction") not in {"both", direction}:
        raise MainAccountPreflightError("main_direction_not_selected")
    if is_traditional_market_closed(symbol):
        raise MainAccountPreflightError("main_market_closed_reference")
    if market.get("market_active") is None:
        raise MainAccountPreflightError("main_market_status_unknown")
    if market.get("market_active") is not True:
        raise MainAccountPreflightError("main_market_inactive")
    if market.get("pool_status") == "inactive":
        raise MainAccountPreflightError("main_liquidity_pool_inactive")
    if market.get("buy_enabled" if side == "buy" else "sell_enabled") is not True:
        raise MainAccountPreflightError("main_market_side_disabled")

    requested_leverage = _decimal(leverage, "invalid_requested_leverage", positive=True)
    configured_leverage = _decimal(settings.get("max_leverage"), "invalid_configured_leverage", positive=True)
    market_leverage_raw = market.get("max_leverage")
    market_leverage = _decimal(market_leverage_raw, "main_market_leverage_unknown", positive=True)
    if requested_leverage * Decimal("2") != (requested_leverage * Decimal("2")).to_integral_value():
        raise MainAccountPreflightError("leverage_half_step_required")
    if requested_leverage > configured_leverage:
        raise MainAccountPreflightError("requested_leverage_exceeds_user_limit")
    if requested_leverage > market_leverage:
        raise MainAccountPreflightError("requested_leverage_exceeds_market_limit")

    if margin_wallet_payload.get("status") != "ok":
        raise MainAccountPreflightError("main_margin_wallet_status_unknown")
    wallets = margin_wallet_payload.get("wallets")
    if not isinstance(wallets, list):
        raise MainAccountPreflightError("main_margin_wallet_unavailable")
    usdt_rows = [
        row for row in wallets
        if isinstance(row, dict) and str(row.get("currency") or "").strip().lower() == "usdt"
    ]
    if len(usdt_rows) != 1:
        raise MainAccountPreflightError("main_margin_usdt_balance_ambiguous")
    free_margin = _decimal(usdt_rows[0].get("activeBalance"), "main_margin_free_balance_unknown")
    if free_margin < 0:
        raise MainAccountPreflightError("main_margin_free_balance_invalid")

    if positions_payload.get("status") != "ok":
        raise MainAccountPreflightError("main_positions_status_unknown")
    if positions_payload.get("hasNext") is True:
        raise MainAccountPreflightError("main_positions_incomplete")
    positions = positions_payload.get("positions")
    if not isinstance(positions, list):
        raise MainAccountPreflightError("main_positions_unavailable")
    committed_margin = Decimal("0")
    for position in positions:
        if not isinstance(position, dict):
            raise MainAccountPreflightError("main_position_data_invalid")
        if str(position.get("status") or "").strip().lower() != "open":
            raise MainAccountPreflightError("main_position_settlement_pending")
        collateral = _decimal(position.get("collateral"), "main_position_collateral_unknown")
        if collateral < 0:
            raise MainAccountPreflightError("main_position_collateral_invalid")
        committed_margin += collateral

    try:
        daily_loss = calculate_daily_realized_loss(
            past_positions_payload=past_positions_payload,
            allocation_usdt=settings.get("allocation_usdt"),
            max_daily_loss_pct=settings.get("max_daily_loss_pct"),
            now=now,
        )
    except MainDailyLossError as exc:
        raise MainAccountPreflightError(str(exc)) from None
    if daily_loss["daily_loss_limit_reached"]:
        raise MainAccountPreflightError("main_daily_loss_limit_reached")

    try:
        open_orders = int(open_margin_orders)
    except (TypeError, ValueError, OverflowError) as exc:
        raise MainAccountPreflightError("main_open_orders_unknown") from exc
    if isinstance(open_margin_orders, bool) or open_orders < 0 or str(open_orders) != str(open_margin_orders):
        raise MainAccountPreflightError("main_open_orders_invalid")

    if delegation_payload.get("status") != "ok":
        raise MainAccountPreflightError("main_delegation_status_unknown")
    limits = delegation_payload.get("limits")
    side_limits = limits.get(side) if isinstance(limits, dict) else None
    if not isinstance(side_limits, list):
        raise MainAccountPreflightError("main_delegation_limit_unavailable")
    matching_limits = []
    for item in side_limits:
        if not isinstance(item, dict):
            continue
        try:
            item_leverage = _decimal(item.get("leverage"), "invalid_delegation_leverage", positive=True)
        except MainAccountPreflightError:
            continue
        if item_leverage == requested_leverage:
            matching_limits.append(item)
    if len(matching_limits) != 1:
        raise MainAccountPreflightError("main_delegation_limit_unknown")
    delegation_limit = _decimal(matching_limits[0].get("limit"), "main_delegation_limit_invalid")
    if delegation_limit <= 0:
        raise MainAccountPreflightError("main_delegation_limit_exhausted")

    allocation = _decimal(settings.get("allocation_usdt"), "invalid_main_allocation", positive=True)
    per_trade_cap = _decimal(settings.get("max_margin_per_trade_usdt"), "invalid_main_trade_margin", positive=True)
    remaining_allocation = max(Decimal("0"), allocation - committed_margin)
    next_trade_margin = min(free_margin, remaining_allocation, per_trade_cap)
    max_positions = int(settings.get("max_concurrent_positions", 0))
    if max_positions < 1:
        raise MainAccountPreflightError("invalid_main_position_limit")

    checks = {
        "market_active": True,
        "market_side_enabled": True,
        "leverage_allowed": True,
        "margin_wallet_readable": True,
        "free_margin_available": next_trade_margin > 0,
        "position_capacity_available": len(positions) < max_positions,
        "no_open_margin_orders": open_orders == 0,
        "delegation_capacity_available": delegation_limit > 0,
        "daily_loss_capacity_available": not daily_loss["daily_loss_limit_reached"],
    }
    ready = all(checks.values())
    base_currency = symbol.removesuffix("USDT")
    return {
        "market_symbol": symbol,
        "direction": direction,
        "exchange_side": side,
        "requested_leverage": format(requested_leverage, "f"),
        "market_max_leverage": format(market_leverage, "f"),
        "free_margin_usdt": format(free_margin, "f"),
        "committed_position_collateral_usdt": format(committed_margin, "f"),
        "remaining_configured_allocation_usdt": format(remaining_allocation, "f"),
        "max_margin_for_next_trade_usdt": format(next_trade_margin, "f"),
        "open_positions": len(positions),
        "max_concurrent_positions": max_positions,
        "open_margin_orders": open_orders,
        "delegation_limit": format(delegation_limit, "f"),
        "delegation_limit_unit": "USDT" if side == "buy" else base_currency,
        **daily_loss,
        "checks": checks,
        "account_preflight_passed": ready,
        "ready_for_manual_review": False,
        "order_book_checked": False,
        "final_risk_checked": False,
        "execution_authorized": False,
        "live_order_submitted": False,
        "funds_reserved": False,
        "note": (
            "این نتیجه فقط پیش‌بررسی حساب است؛ برای محاسبه حجم نهایی، قیمت و عمق سفارش "
            "باید تازه‌سازی شود؛ این کنترل هنوز عمق بازار و ریسک نهایی را نمی‌سنجد و مجوز سفارش نیست."
        ),
    }
