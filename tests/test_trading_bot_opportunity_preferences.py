import pytest

from services.trading_bot_opportunity_preferences import (
    DEFAULT_SYMBOLS,
    ALLOWED_TIMEFRAMES,
    OpportunityPreferencesError,
    available_nobitex_margin_symbols,
    default_opportunity_preferences,
    filter_candidate_directions,
    validate_opportunity_preferences,
)


def market(symbol, *, active=True, supported=True):
    return {
        "symbol": symbol,
        "market_active": active,
        "market_supported": supported,
        "public_market_gate_passed": True,
        "buy_enabled": True,
        "sell_enabled": True,
        "max_leverage": "5",
    }


def rows(*symbols):
    return [{"symbol": symbol, "ticker": symbol.replace("USDT", "-USD")} for symbol in symbols]


def test_market_universe_requires_active_listed_margin_market_and_analyzer_mapping():
    available = available_nobitex_margin_symbols({
        "markets": [
            market("BTCUSDT"),
            market("ETHUSDT", supported=False),
            market("BTCIRT"),
            market("XRPUSDT", active=False),
            market("XAUTUSDT"),
            market("PAXGUSDT"),
            market("TONUSDT"),
        ]
    })
    assert [row["symbol"] for row in available] == ["BTCUSDT", "XAUTUSDT"]
    assert next(row for row in available if row["symbol"] == "XAUTUSDT")["ticker"] == "XAUT-USD"


def test_bot_timeframes_are_limited_to_canonical_swing_engine_support():
    assert ALLOWED_TIMEFRAMES == frozenset({"۵ دقیقه", "۱۵ دقیقه", "۳۰ دقیقه", "۱ ساعت"})


def test_default_preferences_use_seven_markets_including_tether_gold_and_primary_timeframes():
    prefs = default_opportunity_preferences(rows(*DEFAULT_SYMBOLS))
    assert prefs["symbols"] == list(DEFAULT_SYMBOLS)
    assert "XAUTUSDT" in prefs["symbols"]
    assert len(prefs["symbols"]) == 7
    assert prefs["timeframes"] == ["۱۵ دقیقه", "۱ ساعت"]
    assert prefs["direction"] == "both"
    assert prefs["analysis_risk_profile"] == "aggressive"
    assert prefs["strategy"] == "swing"
    assert prefs["mode"] == "paper"
    assert prefs["execution_authorized"] is False


def test_default_preferences_fall_back_to_one_available_market_when_favourites_are_unavailable():
    prefs = default_opportunity_preferences(rows("ADAUSDT", "AVAXUSDT"))
    assert prefs["symbols"] == ["ADAUSDT"]
    assert prefs["execution_authorized"] is False


def test_user_can_select_one_to_ten_symbols_and_up_to_three_timeframes():
    available = rows(*DEFAULT_SYMBOLS, "XAUTUSDT", "ADAUSDT", "AVAXUSDT", "DOTUSDT", "LINKUSDT")
    selected = validate_opportunity_preferences({
        "symbols": ["XAUTUSDT"],
        "timeframes": ["۳۰ دقیقه"],
        "direction": "short",
        "analysis_risk_profile": "conservative",
    }, available_symbols=available)
    assert selected["symbols"] == ["XAUTUSDT"]
    assert selected["timeframes"] == ["۳۰ دقیقه"]
    # The selected Swing profile must reach the canonical analyzer unchanged.
    assert selected["analysis_risk_profile"] == "conservative"
    assert selected["direction"] == "short"
    assert selected["execution_authorized"] is False

    ten_symbols = validate_opportunity_preferences({
        "symbols": [*DEFAULT_SYMBOLS, "ADAUSDT", "AVAXUSDT", "DOTUSDT"],
        "timeframes": ["۱۵ دقیقه", "۳۰ دقیقه", "۱ ساعت"],
        "direction": "both",
        "analysis_risk_profile": "aggressive",
    }, available_symbols=available)
    assert len(ten_symbols["symbols"]) == 10
    assert len(ten_symbols["timeframes"]) == 3


def test_preferences_reject_out_of_range_symbols_timeframes_and_profiles():
    available = rows(*DEFAULT_SYMBOLS, "XAUTUSDT", "ADAUSDT", "AVAXUSDT", "DOTUSDT", "LINKUSDT")
    base = {
        "symbols": ["BTCUSDT"],
        "timeframes": ["۳۰ دقیقه"],
        "direction": "both",
        "analysis_risk_profile": "aggressive",
    }
    invalid = [
        {**base, "symbols": []},
        {**base, "symbols": [*DEFAULT_SYMBOLS, "XAUTUSDT", "ADAUSDT", "AVAXUSDT", "DOTUSDT", "LINKUSDT"]},
        {**base, "symbols": ["NOTREALUSDT"]},
        {**base, "symbols": ["TONUSDT"]},
        {**base, "timeframes": []},
        {**base, "timeframes": ["۱ دقیقه"]},
        {**base, "timeframes": ["روزانه"]},
        {**base, "timeframes": ["۱ دقیقه", "۵ دقیقه", "۱۵ دقیقه", "۳۰ دقیقه"]},
        {**base, "timeframes": ["۲ ساعت"]},
        {**base, "timeframes": ["۴ ساعت"]},
        {**base, "analysis_risk_profile": "high_leverage"},
        {**base, "direction": "buy"},
    ]
    for payload in invalid:
        with pytest.raises(OpportunityPreferencesError):
            validate_opportunity_preferences(payload, available_symbols=available)


def test_legacy_preferences_preserve_available_user_selection_and_drop_retired_markets():
    available = rows(*DEFAULT_SYMBOLS, "XAUTUSDT", "ADAUSDT")
    legacy = {
        "symbols": ["BTCUSDT", "ETHUSDT", "XAUTUSDT", "PAXGUSDT"],
        "timeframes": ["۱۵ دقیقه", "۱ ساعت"],
        "direction": "both",
    }
    migrated = validate_opportunity_preferences(legacy, available_symbols=available, allow_legacy=True)
    assert migrated["symbols"] == ["BTCUSDT", "ETHUSDT", "XAUTUSDT"]
    assert migrated["analysis_risk_profile"] == "aggressive"


def test_legacy_preferences_are_trimmed_to_new_symbol_and_timeframe_limits():
    symbols = [*DEFAULT_SYMBOLS, "ADAUSDT", "AVAXUSDT", "DOTUSDT", "LINKUSDT", "LTCUSDT"]
    available = rows(*symbols)
    legacy = {
        "symbols": symbols,
        "timeframes": ["۱ دقیقه", "۵ دقیقه", "۱۵ دقیقه", "۳۰ دقیقه", "۱ ساعت", "روزانه"],
        "direction": "both",
    }
    migrated = validate_opportunity_preferences(legacy, available_symbols=available, allow_legacy=True)
    assert migrated["symbols"] == symbols[:10]
    assert migrated["timeframes"] == ["۵ دقیقه", "۱۵ دقیقه", "۳۰ دقیقه"]
    assert migrated["analysis_risk_profile"] == "aggressive"


def test_direction_preference_filters_only_candidates_not_signal_generation():
    rows_to_filter = [{"direction": "long"}, {"direction": "short"}, {"direction": "neutral"}]
    assert filter_candidate_directions(rows_to_filter, "long") == [rows_to_filter[0]]
    assert filter_candidate_directions(rows_to_filter, "short") == [rows_to_filter[1]]
    assert filter_candidate_directions(rows_to_filter, "both") == rows_to_filter


def test_swing_analysis_profile_defaults_to_aggressive_and_can_be_switched_to_conservative():
    available = rows(*DEFAULT_SYMBOLS)
    defaulted = validate_opportunity_preferences({"symbols": ["BTCUSDT"], "timeframes": ["۱۵ دقیقه"]}, available_symbols=available)
    conservative = validate_opportunity_preferences({"symbols": ["BTCUSDT"], "timeframes": ["۱۵ دقیقه"], "analysis_risk_profile": "conservative"}, available_symbols=available)
    aggressive = validate_opportunity_preferences({"symbols": ["BTCUSDT"], "timeframes": ["۱۵ دقیقه"], "analysis_risk_profile": "aggressive"}, available_symbols=available)
    assert defaulted["analysis_risk_profile"] == "aggressive"
    assert conservative["analysis_risk_profile"] == "conservative"
    assert aggressive["analysis_risk_profile"] == "aggressive"
    assert conservative["strategy"] == aggressive["strategy"] == "swing"
    assert conservative["execution_authorized"] is aggressive["execution_authorized"] is False
