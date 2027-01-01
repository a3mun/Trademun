"""Read-only, fail-closed account preflight for main-account trade review.

This module does not submit, reserve, amend, or cancel exchange orders.
"""
from __future__ import annotations

from datetime import datetime, timezone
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


def _parse_aware_timestamp(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value.strip():
        raw = value.strip()
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(raw)
        except ValueError:
            return None
    else:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def _evaluate_order_book_snapshot(
    *,
    order_book_snapshot: dict[str, Any] | None,
    side: str,
    required_notional_usdt: Decimal | None,
    reference_now: datetime,
    max_order_book_age_seconds: int,
) -> tuple[bool, str | None]:
    if order_book_snapshot is None:
        return False, "order_book_snapshot_missing"
    if not isinstance(order_book_snapshot, dict):
        return False, "order_book_snapshot_invalid"
    if isinstance(max_order_book_age_seconds, bool) or not isinstance(max_order_book_age_seconds, int) or max_order_book_age_seconds <= 0:
        return False, "order_book_max_age_invalid"
    observed_at = _parse_aware_timestamp(order_book_snapshot.get("observed_at"))
    if observed_at is None:
        return False, "order_book_timestamp_invalid"
    age_seconds = (reference_now - observed_at).total_seconds()
    if age_seconds < -2 or age_seconds > max_order_book_age_seconds:
        return False, "order_book_snapshot_stale"
    try:
        best_bid = _decimal(order_book_snapshot.get("best_bid"), "invalid", positive=True)
        best_ask = _decimal(order_book_snapshot.get("best_ask"), "invalid", positive=True)
    except MainAccountPreflightError:
        return False, "order_book_crossed_or_invalid"
    if best_ask <= best_bid:
        return False, "order_book_crossed_or_invalid"
    liquidity_raw = order_book_snapshot.get("top_liquidity_usdt")
    if liquidity_raw is None:
        qty_key = "best_ask_qty" if side == "buy" else "best_bid_qty"
        price_ref = best_ask if side == "buy" else best_bid
        try:
            qty = _decimal(order_book_snapshot.get(qty_key), "invalid", positive=True)
        except MainAccountPreflightError:
            return False, "order_book_depth_unavailable"
        top_liquidity_usdt = qty * price_ref
    else:
        try:
            top_liquidity_usdt = _decimal(liquidity_raw, "invalid", positive=True)
        except MainAccountPreflightError:
            return False, "order_book_depth_insufficient"
    if required_notional_usdt is not None and top_liquidity_usdt < required_notional_usdt:
        return False, "order_book_depth_insufficient"
    return True, None


def _evaluate_final_risk(
    *,
    risk_estimate: dict[str, Any] | None,
    direction: str,
    allocation_usdt: Decimal,
    next_trade_margin_usdt: Decimal,
    settings: dict[str, Any],
    daily_realized_loss_usdt: Decimal,
) -> tuple[bool, str | None, Decimal | None]:
    if risk_estimate is None:
        return False, "final_risk_estimate_missing", None
    if not isinstance(risk_estimate, dict):
        return False, "final_risk_estimate_invalid", None
    try:
        entry_price = _decimal(risk_estimate.get("entry_price"), "invalid", positive=True)
        stop_loss_price = _decimal(risk_estimate.get("stop_loss_price"), "invalid", positive=True)
        notional_usdt = _decimal(risk_estimate.get("notional_usdt"), "invalid", positive=True)
        required_margin_usdt = _decimal(risk_estimate.get("required_margin_usdt"), "invalid", positive=True)
        fee_rate_raw = risk_estimate.get("fee_rate_per_side", settings.get("fee_rate", "0.0013"))
        fee_rate = _decimal(fee_rate_raw, "invalid")
        risk_per_trade_pct = _decimal(settings.get("risk_per_trade_pct"), "invalid", positive=True)
        max_daily_loss_pct = _decimal(settings.get("max_daily_loss_pct"), "invalid", positive=True)
    except MainAccountPreflightError:
        return False, "final_risk_inputs_invalid", None
    if fee_rate < 0 or fee_rate > Decimal("0.1"):
        return False, "final_risk_fee_rate_invalid", None
    if (direction == "long" and stop_loss_price >= entry_price) or (direction == "short" and stop_loss_price <= entry_price):
        return False, "final_risk_stop_loss_orientation_invalid", None
    if required_margin_usdt > next_trade_margin_usdt:
        return False, "final_risk_margin_exceeded", notional_usdt
    round_trip_fee_usdt = notional_usdt * fee_rate * Decimal("2")
    stop_distance_ratio = abs(entry_price - stop_loss_price) / entry_price
    estimated_sl_loss_usdt = (notional_usdt * stop_distance_ratio) + round_trip_fee_usdt
    max_trade_risk_usdt = allocation_usdt * (risk_per_trade_pct / Decimal("100"))
    if estimated_sl_loss_usdt > max_trade_risk_usdt:
        return False, "final_risk_per_trade_exceeded", notional_usdt
    max_daily_loss_usdt = allocation_usdt * (max_daily_loss_pct / Decimal("100"))
    if estimated_sl_loss_usdt + max(Decimal("0"), daily_realized_loss_usdt) > max_daily_loss_usdt:
        return False, "final_risk_daily_loss_exceeded", notional_usdt
    return True, None, notional_usdt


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
    order_book_snapshot: dict[str, Any] | None = None,
    risk_estimate: dict[str, Any] | None = None,
    max_order_book_age_seconds: int = 15,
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
    reference_now = (
        now.astimezone(timezone.utc)
        if isinstance(now, datetime) and now.tzinfo is not None and now.utcoffset() is not None
        else datetime.now(timezone.utc)
    )
    daily_loss_raw = daily_loss.get("daily_realized_loss_usdt") or "0"
    try:
        daily_loss_usdt = _decimal(daily_loss_raw, "invalid")
    except MainAccountPreflightError:
        daily_loss_usdt = Decimal("0")
    final_risk_checked, final_risk_blocker, required_notional_usdt = _evaluate_final_risk(
        risk_estimate=risk_estimate,
        direction=direction,
        allocation_usdt=allocation,
        next_trade_margin_usdt=next_trade_margin,
        settings=settings,
        daily_realized_loss_usdt=daily_loss_usdt,
    )
    order_book_checked, order_book_blocker = _evaluate_order_book_snapshot(
        order_book_snapshot=order_book_snapshot,
        side=side,
        required_notional_usdt=required_notional_usdt,
        reference_now=reference_now,
        max_order_book_age_seconds=max_order_book_age_seconds,
    )
    checks["order_book_verified"] = order_book_checked
    checks["final_risk_verified"] = final_risk_checked
    ready_for_manual_review = ready and order_book_checked and final_risk_checked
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
        "ready_for_manual_review": ready_for_manual_review,
        "order_book_checked": order_book_checked,
        "order_book_blocker": order_book_blocker,
        "final_risk_checked": final_risk_checked,
        "final_risk_blocker": final_risk_blocker,
        "execution_authorized": False,
        "live_orders_enabled": False,
        "live_order_submitted": False,
        "funds_reserved": False,
        "note": (
            "این نتیجه فقط پیش‌بررسی read-only است و مجوز ارسال سفارش واقعی نیست؛ "
            "برای تأیید دستی باید حساب، عمق دفتر سفارش تازه و ریسک نهایی همگی تأیید شوند."
        ),
    }
