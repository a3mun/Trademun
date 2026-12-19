"""Per-session Nobitex opportunity scan preferences.

Preferences bound the workload while selecting parameters for Trademun's
canonical swing analyzer. They never authorize exchange execution.
"""
from __future__ import annotations

from typing import Any

from core.contracts import TIMEFRAME_SPECS
from core.nobitex_fetcher import get_nobitex_symbols_map, map_symbol_to_nobitex
from core.strategies import get_strategy

# Seven default markets include the six core crypto pairs plus Tether Gold.
DEFAULT_SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "DOGEUSDT", "XAUTUSDT")
# Kept as an empty compatibility constant for older imports. No symbol is pinned.
REQUIRED_SYMBOLS: tuple[str, ...] = ()
RETIRED_SYMBOLS = frozenset({"TONUSDT", "PAXGUSDT"})
DEFAULT_TIMEFRAMES = ("۱۵ دقیقه", "۱ ساعت")
LOCKED_TIMEFRAMES = frozenset({"۱ دقیقه", "روزانه"})
ALLOWED_TIMEFRAMES = frozenset(
    timeframe
    for timeframe in get_strategy("swing").get("recommended_tfs", [])
    if timeframe in TIMEFRAME_SPECS and timeframe not in LOCKED_TIMEFRAMES
)
MAX_SELECTED_SYMBOLS = 10
MAX_CUSTOM_SYMBOLS = MAX_SELECTED_SYMBOLS
MAX_SELECTED_TIMEFRAMES = 3
MAX_ANALYSIS_ATTEMPTS = MAX_SELECTED_SYMBOLS * MAX_SELECTED_TIMEFRAMES
VALID_DIRECTIONS = frozenset({"long", "short", "both"})
VALID_ANALYSIS_RISK_PROFILES = frozenset({"aggressive", "conservative"})


class OpportunityPreferencesError(ValueError):
    """Invalid or unavailable user scan preferences."""


def available_nobitex_margin_symbols(catalog: dict[str, Any]) -> list[dict[str, Any]]:
    """Expose listed USDT margin markets with Trademun analyzer mappings."""
    markets = catalog.get("markets") if isinstance(catalog, dict) else None
    if not isinstance(markets, list):
        raise OpportunityPreferencesError("nobitex_market_catalog_unavailable")
    reverse = {value.upper(): key for key, value in get_nobitex_symbols_map().items()}
    result = []
    for market in markets:
        if not isinstance(market, dict):
            continue
        symbol = str(market.get("symbol") or "").upper()
        if symbol in RETIRED_SYMBOLS:
            continue
        internal = reverse.get(symbol)
        if (
            not symbol.endswith("USDT")
            or market.get("market_supported") is False
            or market.get("market_active") is not True
            or not internal
            or map_symbol_to_nobitex(internal) != symbol
        ):
            continue
        result.append({
            "symbol": symbol,
            "ticker": internal,
            "base_currency": market.get("base_currency") or symbol[:-4],
            "market_active": market.get("market_active") is True,
            "buy_enabled": market.get("buy_enabled") is True,
            "sell_enabled": market.get("sell_enabled") is True,
            "pool_status": market.get("pool_status"),
            "max_leverage": market.get("max_leverage"),
            "daily_position_fee_rate": market.get("daily_position_fee_rate"),
        })
    return sorted(result, key=lambda row: row["symbol"])


def default_opportunity_preferences(available_symbols: list[dict[str, Any]]) -> dict[str, Any]:
    available = {str(row.get("symbol") or "").upper() for row in available_symbols}
    selected = [symbol for symbol in DEFAULT_SYMBOLS if symbol in available]
    if not selected and available:
        selected = [sorted(available)[0]]
    if not selected:
        raise OpportunityPreferencesError("no_supported_margin_markets_available")
    return {
        "mode": "paper",
        "symbols": selected,
        "timeframes": list(DEFAULT_TIMEFRAMES),
        "direction": "both",
        "strategy": "swing",
        "analysis_risk_profile": "aggressive",
        "execution_authorized": False,
    }


def validate_opportunity_preferences(
    payload: Any,
    *,
    available_symbols: list[dict[str, Any]],
    allow_legacy: bool = False,
) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise OpportunityPreferencesError("invalid_opportunity_preferences")
    available = {
        str(row.get("symbol") or "").upper()
        for row in available_symbols
        if isinstance(row, dict)
    }
    if not available:
        raise OpportunityPreferencesError("no_supported_margin_markets_available")

    symbols = payload.get("symbols")
    if allow_legacy and isinstance(symbols, list):
        legacy_symbols = [
            str(item).upper()
            for item in symbols
            if isinstance(item, str)
            and str(item).upper() not in RETIRED_SYMBOLS
            and str(item).upper() in available
        ]
        if legacy_symbols:
            symbols = legacy_symbols[:MAX_SELECTED_SYMBOLS]
        else:
            symbols = default_opportunity_preferences(available_symbols)["symbols"]
    if (
        not isinstance(symbols, list)
        or not 1 <= len(symbols) <= MAX_SELECTED_SYMBOLS
        or any(not isinstance(item, str) for item in symbols)
        or len({item.upper() for item in symbols}) != len(symbols)
    ):
        raise OpportunityPreferencesError("invalid_selected_symbols")
    normalized_symbols = [item.upper() for item in symbols]
    if any(item in RETIRED_SYMBOLS or item not in available for item in normalized_symbols):
        raise OpportunityPreferencesError("selected_symbol_not_available")

    timeframes = payload.get("timeframes")
    swing_tfs = set(get_strategy("swing").get("recommended_tfs", []))
    if allow_legacy and isinstance(timeframes, list):
        legacy_timeframes = list(dict.fromkeys(
            item for item in timeframes
            if isinstance(item, str) and item in ALLOWED_TIMEFRAMES
        ))
        timeframes = legacy_timeframes[:MAX_SELECTED_TIMEFRAMES] or list(DEFAULT_TIMEFRAMES)
    if (
        not isinstance(timeframes, list)
        or not 1 <= len(timeframes) <= MAX_SELECTED_TIMEFRAMES
        or any(not isinstance(item, str) or item not in TIMEFRAME_SPECS for item in timeframes)
        or len(set(timeframes)) != len(timeframes)
        or any(item not in ALLOWED_TIMEFRAMES for item in timeframes)
    ):
        raise OpportunityPreferencesError("invalid_selected_timeframes")
    if len(normalized_symbols) * len(timeframes) > MAX_ANALYSIS_ATTEMPTS:
        raise OpportunityPreferencesError("scan_workload_limit_exceeded")

    direction = payload.get("direction", "both")
    if direction not in VALID_DIRECTIONS:
        raise OpportunityPreferencesError("invalid_selected_direction")
    analysis_risk_profile = str(payload.get("analysis_risk_profile", "aggressive")).strip().lower()
    if analysis_risk_profile not in VALID_ANALYSIS_RISK_PROFILES:
        raise OpportunityPreferencesError("invalid_analysis_risk_profile")

    return {
        "mode": "paper",
        "symbols": normalized_symbols,
        "timeframes": list(timeframes),
        "direction": direction,
        "strategy": "swing",
        "analysis_risk_profile": analysis_risk_profile,
        "execution_authorized": False,
    }


def filter_candidate_directions(
    candidates: list[dict[str, Any]], direction: str
) -> list[dict[str, Any]]:
    if direction == "both":
        return candidates
    return [row for row in candidates if row.get("direction") == direction]
