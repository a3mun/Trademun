import pytest

from services.trading_bot_opportunity_preferences import (
    OpportunityPreferencesError,
    available_nobitex_margin_symbols,
    default_opportunity_preferences,
    filter_candidate_directions,
    validate_opportunity_preferences,
)


def market(symbol, *, active=True, gate=True):
    return {
        "symbol": symbol,
        "market_active": active,
        "public_market_gate_passed": gate,
    }


def test_market_universe_requires_active_public_margin_market_and_analyzer_mapping():
    rows = available_nobitex_margin_symbols({
        "markets": [
            market("BTCUSDT"),
            market("ETHUSDT", gate=False),
            market("TONUSDT", active=False),
            market("BTCIRT"),
            market("XRPUSDT", active=False),
        ]
    })
    assert rows == [{"symbol": "BTCUSDT", "ticker": "BTC-USD"}]


def test_default_preferences_keep_existing_nobitex_watchlist_and_paper_mode():
    available = [
        {"symbol": item, "ticker": item.replace("USDT", "-USD")}
        for item in ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "XAUTUSDT", "PAXGUSDT")
    ]
    prefs = default_opportunity_preferences(available)
    assert prefs["symbols"] == [row["symbol"] for row in available]
    assert prefs["timeframes"] == ["۱۵ دقیقه", "۱ ساعت"]
    assert prefs["direction"] == "both"
    assert prefs["mode"] == "paper"
    assert prefs["execution_authorized"] is False


def test_preferences_validate_symbol_count_timeframes_and_direction():
    available = [{"symbol": f"S{i}USDT", "ticker": f"S{i}-USD"} for i in range(1, 22)]
    base = {
        "symbols": [f"S{i}USDT" for i in range(1, 21)],
        "timeframes": ["۱۵ دقیقه", "۱ ساعت"],
        "direction": "short",
    }
    result = validate_opportunity_preferences(base, available_symbols=available)
    assert len(result["symbols"]) == 20
    assert result["strategy"] == "swing"
    assert result["analysis_risk_profile"] == "aggressive"
    assert result["execution_authorized"] is False

    for bad in (
        {**base, "symbols": []},
        {**base, "symbols": [f"S{i}USDT" for i in range(1, 22)]},
        {**base, "symbols": ["NOTREALUSDT"]},
        {**base, "timeframes": ["۲ ساعت"]},
        {**base, "symbols": [f"S{i}USDT" for i in range(1, 8)], "timeframes": ["۱ دقیقه", "۵ دقیقه", "۱۵ دقیقه", "۳۰ دقیقه", "۱ ساعت", "روزانه"]},
        {**base, "direction": "buy"},
    ):
        with pytest.raises(OpportunityPreferencesError):
            validate_opportunity_preferences(bad, available_symbols=available)


def test_direction_preference_filters_only_candidates_not_signal_generation():
    rows = [{"direction": "long"}, {"direction": "short"}, {"direction": "neutral"}]
    assert filter_candidate_directions(rows, "long") == [rows[0]]
    assert filter_candidate_directions(rows, "short") == [rows[1]]
    assert filter_candidate_directions(rows, "both") == rows
