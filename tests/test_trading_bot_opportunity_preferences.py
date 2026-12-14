import pytest

from services.trading_bot_opportunity_preferences import (
    OpportunityPreferencesError,
    available_nobitex_margin_symbols,
    default_opportunity_preferences,
    filter_candidate_directions,
    REQUIRED_SYMBOLS,
    validate_opportunity_preferences,
)


def market(symbol, *, active=True, gate=True, pool_status=None):
    return {
        "symbol": symbol,
        "market_active": active,
        "public_market_gate_passed": gate,
        "pool_status": pool_status,
    }


def test_market_universe_requires_listed_margin_market_and_analyzer_mapping():
    rows = available_nobitex_margin_symbols({
        "markets": [
            market("BTCUSDT"),
            market("ETHUSDT", gate=False, pool_status="exhausted"),
            market("BTCIRT"),
            market("XRPUSDT", active=False),
            market("PAXGUSDT"),
            market("TONUSDT"),
        ]
    })
    assert rows == [
        {"symbol": "BTCUSDT", "ticker": "BTC-USD"},
        {"symbol": "ETHUSDT", "ticker": "ETH-USD"},
    ]
    # A pool/public execution gate does not suppress analysis, but an inactive
    # margin market must not enter the scanner universe.


def test_default_preferences_keep_existing_nobitex_watchlist_and_paper_mode():
    available = [
        {"symbol": item, "ticker": item.replace("USDT", "-USD")}
        for item in (*REQUIRED_SYMBOLS, "XAUTUSDT", "PAXGUSDT")
    ]
    prefs = default_opportunity_preferences(available)
    assert prefs["symbols"] == list(REQUIRED_SYMBOLS)
    assert prefs["timeframes"] == ["۱۵ دقیقه", "۱ ساعت"]
    assert prefs["direction"] == "both"
    assert prefs["mode"] == "paper"
    assert prefs["execution_authorized"] is False


def test_default_preferences_skip_only_the_core_market_that_is_unavailable():
    available = [
        {"symbol": item, "ticker": item.replace("USDT", "-USD")}
        for item in REQUIRED_SYMBOLS[:-1]
    ]
    prefs = default_opportunity_preferences(available)
    assert prefs["symbols"] == list(REQUIRED_SYMBOLS[:-1])
    assert prefs["execution_authorized"] is False


def test_preferences_validate_available_core_symbols_three_customs_and_workload():
    available_symbols = [*REQUIRED_SYMBOLS, "XAUTUSDT", "ADAUSDT", "AVAXUSDT", "DOTUSDT", "LINKUSDT"]
    available = [{"symbol": item, "ticker": item.replace("USDT", "-USD")} for item in available_symbols]
    base = {
        "symbols": [*REQUIRED_SYMBOLS, "XAUTUSDT", "ADAUSDT", "AVAXUSDT"],
        "timeframes": ["۱۵ دقیقه", "۱ ساعت"],
        "direction": "short",
    }
    result = validate_opportunity_preferences(base, available_symbols=available)
    assert len(result["symbols"]) == 9
    assert result["symbols"][:6] == list(REQUIRED_SYMBOLS)
    assert result["strategy"] == "swing"
    assert result["analysis_risk_profile"] == "aggressive"
    assert result["execution_authorized"] is False

    partial = validate_opportunity_preferences(
        {
            "symbols": [*REQUIRED_SYMBOLS[:-1], "XAUTUSDT"],
            "timeframes": ["۱۵ دقیقه", "۱ ساعت"],
            "direction": "both",
        },
        available_symbols=[row for row in available if row["symbol"] != REQUIRED_SYMBOLS[-1]],
    )
    assert partial["symbols"] == [*REQUIRED_SYMBOLS[:-1], "XAUTUSDT"]

    for bad in (
        {**base, "symbols": [*REQUIRED_SYMBOLS[:-1], "XAUTUSDT"]},
        {**base, "symbols": [*REQUIRED_SYMBOLS, "XAUTUSDT", "ADAUSDT", "AVAXUSDT", "DOTUSDT"]},
        {**base, "symbols": [*REQUIRED_SYMBOLS, "NOTREALUSDT"]},
        {**base, "symbols": [*REQUIRED_SYMBOLS, "TONUSDT"]},
        {**base, "timeframes": ["۲ ساعت"]},
        {**base, "symbols": [*REQUIRED_SYMBOLS, "XAUTUSDT", "ADAUSDT", "AVAXUSDT"], "timeframes": ["۱ دقیقه", "۵ دقیقه", "۱۵ دقیقه", "۳۰ دقیقه", "۱ ساعت", "روزانه"]},
        {**base, "direction": "buy"},
    ):
        with pytest.raises(OpportunityPreferencesError):
            validate_opportunity_preferences(bad, available_symbols=available)


def test_legacy_preferences_are_migrated_to_required_symbols_and_three_customs():
    available = [{"symbol": item, "ticker": item.replace("USDT", "-USD")} for item in (*REQUIRED_SYMBOLS, "XAUTUSDT", "ADAUSDT", "AVAXUSDT")]
    legacy = {
        "symbols": ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "XAUTUSDT", "PAXGUSDT"],
        "timeframes": ["۱۵ دقیقه", "۱ ساعت"],
        "direction": "both",
    }
    migrated = validate_opportunity_preferences(legacy, available_symbols=available, allow_legacy=True)
    assert migrated["symbols"] == [*REQUIRED_SYMBOLS, "XAUTUSDT"]


def test_direction_preference_filters_only_candidates_not_signal_generation():
    rows = [{"direction": "long"}, {"direction": "short"}, {"direction": "neutral"}]
    assert filter_candidate_directions(rows, "long") == [rows[0]]
    assert filter_candidate_directions(rows, "short") == [rows[1]]
    assert filter_candidate_directions(rows, "both") == rows
