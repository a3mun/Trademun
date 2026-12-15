import pytest

from services.trading_bot_opportunity_preferences import (
    OpportunityPreferencesError,
    available_nobitex_margin_symbols,
    default_opportunity_preferences,
    filter_candidate_directions,
    REQUIRED_SYMBOLS,
    validate_opportunity_preferences,
)


def market(symbol, *, active=True, gate=True):
    return {
        "symbol": symbol,
        "market_active": active,
        "public_market_gate_passed": gate,
        "buy_enabled": True,
        "sell_enabled": True,
        "max_leverage": "5",
    }


def test_market_universe_requires_listed_margin_market_and_analyzer_mapping():
    rows = available_nobitex_margin_symbols({
        "markets": [
            market("BTCUSDT"),
            market("ETHUSDT", gate=False),
            market("BTCIRT"),
            market("XRPUSDT", active=False),
            market("PAXGUSDT"),
            market("TONUSDT"),
        ]
    })
    assert rows == [
        {"symbol": "BTCUSDT", "ticker": "BTC-USD", "buy_enabled": True, "sell_enabled": True, "max_leverage": "5"},
        {"symbol": "ETHUSDT", "ticker": "ETH-USD", "buy_enabled": True, "sell_enabled": True, "max_leverage": "5"},
    ]


def test_active_market_scan_does_not_filter_full_or_unknown_pool_capacity():
    rows = available_nobitex_margin_symbols({
        "markets": [
            {**market("BTCUSDT"), "pool_status": "exhausted"},
            {**market("ETHUSDT"), "pool_status": "unknown"},
            {**market("XRPUSDT", active=False), "pool_status": "active"},
        ]
    })
    assert [row["symbol"] for row in rows] == ["BTCUSDT", "ETHUSDT"]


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


def test_preferences_validate_available_core_symbols_and_bounded_custom_markets():
    extra_symbols = ["XAUTUSDT", "ADAUSDT", "AVAXUSDT", "DOTUSDT", "LINKUSDT", *[f"COIN{i}USDT" for i in range(1, 16)]]
    available_symbols = [*REQUIRED_SYMBOLS, *extra_symbols]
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
        {**base, "symbols": [*REQUIRED_SYMBOLS, *[f"COIN{i}USDT" for i in range(1, 16)] ]},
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
