"""Independent, fail-closed settings for the live Nobitex semi-automatic account.

These settings are intentionally separate from paper-session configuration.
They configure risk and analysis only; they never authorize an exchange order.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any

from services.trading_bot_timeframes import ALLOWED_TIMEFRAMES, LOCKED_TIMEFRAMES

ZERO = Decimal("0")
LOCKED_MAIN_TIMEFRAMES = LOCKED_TIMEFRAMES


class MainTradingSettingsError(ValueError):
    """Invalid live-account settings."""


def _decimal(value: Any, field: str, *, positive: bool = False) -> Decimal:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise MainTradingSettingsError(f"invalid_{field}") from exc
    if not number.is_finite() or (positive and number <= ZERO):
        raise MainTradingSettingsError(f"invalid_{field}")
    return number


def normalize_main_trading_settings(
    payload: dict[str, Any],
    *,
    is_admin: bool,
    valid_timeframes: set[str],
) -> dict[str, Any]:
    """Validate a saved configuration without connecting to or trading on Nobitex."""
    if not isinstance(payload, dict):
        raise MainTradingSettingsError("invalid_main_settings")
    if payload.get("manual_approval_required") is not True:
        raise MainTradingSettingsError("manual_order_approval_must_remain_enabled")

    allocation = _decimal(payload.get("allocation_usdt"), "allocation_usdt", positive=True)
    margin_mode = str(payload.get("max_margin_per_trade_mode", "fixed")).strip().lower()
    if margin_mode not in {"fixed", "percentage"}:
        raise MainTradingSettingsError("invalid_main_margin_mode")
    margin_percentage = None
    if margin_mode == "percentage":
        margin_percentage = _decimal(payload.get("max_margin_per_trade_pct"), "max_margin_per_trade_pct", positive=True)
        if not Decimal("0.1") <= margin_percentage <= Decimal("100"):
            raise MainTradingSettingsError("main_margin_percentage_out_of_range")
        margin = allocation * margin_percentage / Decimal("100")
    else:
        margin = _decimal(payload.get("max_margin_per_trade_usdt"), "max_margin_per_trade_usdt", positive=True)
    risk = _decimal(payload.get("risk_per_trade_pct", "1.25"), "risk_per_trade_pct", positive=True)
    daily_loss = _decimal(payload.get("max_daily_loss_pct", "5.5"), "max_daily_loss_pct", positive=True)
    fee = _decimal(payload.get("fee_rate", "0.0013"), "fee_rate")
    slippage = _decimal(payload.get("slippage_rate", "0.0005"), "slippage_rate")

    if margin > allocation:
        raise MainTradingSettingsError("main_margin_exceeds_allocation")
    if not Decimal("0.1") <= risk <= Decimal("2.5"):
        raise MainTradingSettingsError("main_risk_per_trade_out_of_range")
    if not Decimal("0.5") <= daily_loss <= Decimal("10"):
        raise MainTradingSettingsError("main_daily_loss_out_of_range")
    if fee < ZERO or fee > Decimal("0.1"):
        raise MainTradingSettingsError("invalid_fee_rate")
    if slippage < ZERO or slippage > Decimal("0.05"):
        raise MainTradingSettingsError("invalid_slippage_rate")

    max_positions = payload.get("max_concurrent_positions", 4)
    max_daily_entries = payload.get("max_daily_trades", 8)
    max_leverage = _decimal(payload.get("max_leverage", 5), "max_leverage", positive=True)
    requested_risk_profile = payload.get("risk_profile")
    risk_profile = (
        str(requested_risk_profile).strip().lower()
        if requested_risk_profile is not None
        else "high_leverage" if max_leverage >= Decimal("6")
        else "aggressive" if max_leverage >= Decimal("4")
        else "conservative"
    )
    risk_acknowledged = payload.get("risk_acknowledged", False)
    if any(isinstance(v, bool) or not isinstance(v, int) for v in (max_positions, max_daily_entries)):
        raise MainTradingSettingsError("main_integer_limits_required")
    position_cap = 8
    entry_cap = 15
    if not 1 <= max_positions <= position_cap:
        raise MainTradingSettingsError("main_concurrent_position_limit_out_of_range")
    if not 1 <= max_daily_entries <= entry_cap:
        raise MainTradingSettingsError("main_daily_entry_limit_out_of_range")
    if not Decimal("1") <= max_leverage <= Decimal("10"):
        raise MainTradingSettingsError("main_leverage_limit_out_of_range")
    if max_leverage * Decimal("2") != (max_leverage * Decimal("2")).to_integral_value():
        raise MainTradingSettingsError("main_leverage_half_step_required")
    profile_ranges = {"conservative": (Decimal("1"), Decimal("3")), "aggressive": (Decimal("3"), Decimal("5.5")), "high_leverage": (Decimal("6"), Decimal("10"))}
    if risk_profile not in profile_ranges:
        raise MainTradingSettingsError("invalid_main_risk_profile")
    profile_min, profile_max = profile_ranges[risk_profile]
    if not profile_min <= max_leverage <= profile_max:
        raise MainTradingSettingsError("main_leverage_outside_risk_profile")
    if not isinstance(risk_acknowledged, bool):
        raise MainTradingSettingsError("invalid_main_risk_acknowledgement")
    if risk_profile == "high_leverage" and risk_acknowledged is not True:
        raise MainTradingSettingsError("main_high_leverage_acknowledgement_required")
    if risk * Decimal(max_positions) > daily_loss:
        raise MainTradingSettingsError("main_aggregate_risk_exceeds_daily_loss")

    symbols = payload.get("symbols")
    timeframes = payload.get("timeframes")
    if not isinstance(symbols, list) or not 1 <= len(symbols) <= 10:
        raise MainTradingSettingsError("invalid_main_symbols")
    normalized_symbols = []
    for value in symbols:
        symbol = str(value).strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{4,24}", symbol) or symbol in normalized_symbols:
            raise MainTradingSettingsError("invalid_main_symbols")
        normalized_symbols.append(symbol)
    if not isinstance(timeframes, list) or not 1 <= len(timeframes) <= 3:
        raise MainTradingSettingsError("invalid_main_timeframes")
    normalized_timeframes = []
    for value in timeframes:
        timeframe = str(value).strip()
        if (
            timeframe not in valid_timeframes
            or timeframe not in ALLOWED_TIMEFRAMES
            or timeframe in LOCKED_MAIN_TIMEFRAMES
            or timeframe in normalized_timeframes
        ):
            raise MainTradingSettingsError("invalid_main_timeframes")
        normalized_timeframes.append(timeframe)
    if len(normalized_symbols) * len(normalized_timeframes) > 30:
        raise MainTradingSettingsError("main_scan_workload_limit_exceeded")

    direction = str(payload.get("direction", "both")).strip().lower()
    if direction not in {"long", "short", "both"}:
        raise MainTradingSettingsError("invalid_main_direction")
    analysis_profile = str(payload.get("analysis_risk_profile", "aggressive")).strip().lower()
    if analysis_profile not in {"conservative", "aggressive"}:
        raise MainTradingSettingsError("invalid_main_analysis_risk_profile")
    move_to_breakeven = payload.get("move_stop_to_breakeven_after_tp1", True)
    if not isinstance(move_to_breakeven, bool):
        raise MainTradingSettingsError("invalid_main_breakeven_setting")
        auto_leverage = payload.get("auto_leverage", False)
        if not isinstance(auto_leverage, bool):
        raise MainTradingSettingsError("invalid_main_auto_leverage_setting")

    return {
        "mode": "semi_auto",
        "allocation_usdt": format(allocation, "f"),
        "max_margin_per_trade_usdt": format(margin, "f"),
        "max_margin_per_trade_mode": margin_mode,
        "max_margin_per_trade_pct": format(margin_percentage, "f") if margin_percentage is not None else None,
        "risk_per_trade_pct": format(risk, "f"),
        "max_daily_loss_pct": format(daily_loss, "f"),
        "max_concurrent_positions": max_positions,
        "max_daily_trades": max_daily_entries,
        "max_leverage": float(max_leverage),
        "risk_profile": risk_profile,
        "risk_acknowledged": risk_acknowledged,
        "fee_rate": format(fee, "f"),
        "slippage_rate": format(slippage, "f"),
        "symbols": normalized_symbols,
        "timeframes": normalized_timeframes,
        "direction": direction,
        "analysis_risk_profile": analysis_profile,
        "move_stop_to_breakeven_after_tp1": move_to_breakeven,
        "auto_leverage": auto_leverage,
        "manual_approval_required": True,
        "live_orders_enabled": False,
        "withdrawals_enabled": False,
        "execution_authorized": False,
    }
