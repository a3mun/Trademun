"""Per-session Nobitex opportunity scan preferences.

These preferences filter the canonical Trademun analyzer output; they never
change analyzer strategy, confidence thresholds, risk profile, or signal rules.
"""
from __future__ import annotations

from typing import Any

from core.contracts import TIMEFRAME_SPECS
from core.nobitex_fetcher import get_nobitex_symbols_map, map_symbol_to_nobitex
from core.strategies import get_strategy

# Six supported Trademun crypto favourites are pinned for every bot user.
# PAXG is excluded because Nobitex does not offer it in the target margin market.
REQUIRED_SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "DOGEUSDT")
RETIRED_SYMBOLS = frozenset({"TONUSDT"})
DEFAULT_SYMBOLS = REQUIRED_SYMBOLS
DEFAULT_TIMEFRAMES = ("۱۵ دقیقه", "۱ ساعت")
MAX_ANALYSIS_ATTEMPTS = 40
MAX_CUSTOM_SYMBOLS = MAX_ANALYSIS_ATTEMPTS - len(REQUIRED_SYMBOLS)
MAX_SELECTED_SYMBOLS = len(REQUIRED_SYMBOLS) + MAX_CUSTOM_SYMBOLS
VALID_DIRECTIONS = frozenset({"long", "short", "both"})


class OpportunityPreferencesError(ValueError):
    """Invalid or unavailable user scan preferences."""


def available_nobitex_margin_symbols(catalog: dict[str, Any]) -> list[dict[str, Any]]:
    """Expose listed USDT margin markets with Trademun mappings for analysis.

    Only active markets mapped to Trademun are scanned. Paper simulation does
    not require personal delegation or pool capacity; live exchange execution
    must validate those account- and pool-specific constraints separately.
    """
    markets = catalog.get("markets") if isinstance(catalog, dict) else None
    if not isinstance(markets, list):
        raise OpportunityPreferencesError("nobitex_market_catalog_unavailable")
    reverse = {value.upper(): key for key, value in get_nobitex_symbols_map().items()}
    result = []
    for market in markets:
        if not isinstance(market, dict):
            continue
        symbol = str(market.get("symbol") or "").upper()
        if symbol == "PAXGUSDT" or symbol in RETIRED_SYMBOLS:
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
            "buy_enabled": market.get("buy_enabled") is True,
            "sell_enabled": market.get("sell_enabled") is True,
            "max_leverage": market.get("max_leverage"),
        })
    return sorted(result, key=lambda row: row["symbol"])


def default_opportunity_preferences(available_symbols: list[dict[str, str]]) -> dict[str, Any]:
    available = {row["symbol"] for row in available_symbols}
    selected = [symbol for symbol in REQUIRED_SYMBOLS if symbol in available]
    if not selected:
        raise OpportunityPreferencesError("no_required_favourite_margin_markets_available")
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
    available_symbols: list[dict[str, str]],
    allow_legacy: bool = False,
) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise OpportunityPreferencesError("invalid_opportunity_preferences")
    available = {row["symbol"] for row in available_symbols}
    active_required = [symbol for symbol in REQUIRED_SYMBOLS if symbol in available]
    if not active_required:
        raise OpportunityPreferencesError("no_required_favourite_margin_markets_available")
    symbols = payload.get("symbols")
    if allow_legacy and isinstance(symbols, list):
        legacy_extras = [
            str(item).upper() for item in symbols
            if isinstance(item, str) and str(item).upper() not in REQUIRED_SYMBOLS
            and str(item).upper() not in RETIRED_SYMBOLS
            and str(item).upper() in available
        ][:MAX_CUSTOM_SYMBOLS]
        payload = {**payload, "symbols": [*active_required, *legacy_extras]}
        symbols = payload["symbols"]
    if (
        not isinstance(symbols, list)
        or not len(active_required) <= len(symbols) <= MAX_SELECTED_SYMBOLS
        or any(not isinstance(item, str) for item in symbols)
        or len({item.upper() for item in symbols}) != len(symbols)
    ):
        raise OpportunityPreferencesError("invalid_selected_symbols")
    normalized_symbols = [item.upper() for item in symbols]
    if any(item in RETIRED_SYMBOLS for item in normalized_symbols):
        raise OpportunityPreferencesError("selected_symbol_not_available")
    if any(item not in available for item in normalized_symbols):
        raise OpportunityPreferencesError("selected_symbol_not_available")
    if not set(active_required).issubset(normalized_symbols):
        raise OpportunityPreferencesError("required_favourite_symbols_cannot_be_removed")
    custom_symbols = [item for item in normalized_symbols if item not in REQUIRED_SYMBOLS]
    if len(custom_symbols) > MAX_CUSTOM_SYMBOLS:
        raise OpportunityPreferencesError("too_many_custom_symbols")
    timeframes = payload.get("timeframes")
    swing_tfs = set(get_strategy("swing").get("recommended_tfs", []))
    if (
        not isinstance(timeframes, list)
        or not timeframes
        or len(timeframes) > len(TIMEFRAME_SPECS)
        or any(not isinstance(item, str) or item not in TIMEFRAME_SPECS for item in timeframes)
        or len(set(timeframes)) != len(timeframes)
        or any(item not in swing_tfs for item in timeframes)
    ):
        raise OpportunityPreferencesError("invalid_selected_timeframes")
    if len(normalized_symbols) * len(timeframes) > MAX_ANALYSIS_ATTEMPTS:
        raise OpportunityPreferencesError("scan_workload_limit_exceeded")
    direction = payload.get("direction")
    if direction not in VALID_DIRECTIONS:
        raise OpportunityPreferencesError("invalid_selected_direction")
    return {
        "mode": "paper",
        "symbols": normalized_symbols,
        "timeframes": timeframes,
        "direction": direction,
        # These are intentionally fixed: UI preferences cannot rewrite the analyzer.
        "strategy": "swing",
        "analysis_risk_profile": "aggressive",
        "execution_authorized": False,
    }


def filter_candidate_directions(
    candidates: list[dict[str, Any]], direction: str
) -> list[dict[str, Any]]:
    if direction == "both":
        return candidates
    return [row for row in candidates if row.get("direction") == direction]
