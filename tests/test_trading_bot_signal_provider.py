from unittest.mock import patch

import pytest

from services.trading_bot_signal_provider import analyze_bot_symbol


def good_result(**overrides):
    result = {
        "source_requested": "nobitex",
        "source": "nobitex",
        "is_fallback": False,
        "direction": "long",
        "confidence": 82,
        "price": 100.0,
        "signal_entry_price": 100.0,
        "sl": 95.0,
        "tp": 112.0,
        "rr_net": 1.8,
        "rr_gross": 2.4,
        "is_worthwhile": True,
        "timeframe_viable": True,
        "tp_levels": {"tp1": 105, "tp2": 108, "tp3": 112},
        "fee_pct": 0.1,
        "fee_ratio": 0.02,
        "breakeven_pct": 0.2,
        "execution_cost": {"total_pct": 0.2},
        "regime": "trend",
        "consensus": "bullish",
        "multi_tf_ok": True,
        "analyzer_version": "test",
        "fingerprint": "abc",
        "score": 0.08,
        "raw_score": 0.08,
        "adx": 14.2,
        "votes_long": 2,
        "votes_short": 1,
        "votes_neutral": 2,
        "required_votes": 3,
        "adx_ok": False,
        "signal": "LONG",
        "thresholds_used": {"min_confidence": 50, "min_adx": 18},
        "neutral_explain": {"reasons": ["رأی هم‌جهت کافی نیست"]},
    }
    result.update(overrides)
    return result


def test_adapter_calls_existing_analyzer_for_nobitex_futures():
    with patch(
        "services.analyzer_service.analyze_multi_tf",
        return_value={"۱۵ دقیقه": good_result()},
    ) as analyzer:
        report = analyze_bot_symbol("BTCUSDT", timeframes=["۱۵ دقیقه"])

    analyzer.assert_called_once_with(
        ticker="BTCUSDT",
        source="nobitex",
        tf_list=["۱۵ دقیقه"],
        market_type="futures",
        risk_profile="aggressive",
        strategy="swing",
    )
    assert report["candidate_count"] == 1
    assert report["candidates"][0]["rr_net"] == 1.8
    assert report["candidates"][0]["rr_gross"] == 2.4
    assert report["execution_authorized"] is False
    assert report["candidates"][0]["execution_authorized"] is False


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"is_fallback": True}, "fallback_data"),
        ({"direction": "neutral", "signal": "NEUTRAL"}, "no_directional_signal"),
        ({"sl": 105}, "invalid_long_geometry"),
        ({"price": float("inf"), "signal_entry_price": float("inf")}, "invalid_trade_levels"),
        ({"sl": float("nan")}, "invalid_trade_levels"),
        ({"tp": True}, "invalid_trade_levels"),
        ({"confidence": float("nan")}, "invalid_confidence"),
        ({"confidence": True}, "invalid_confidence"),
    ],
)
def test_unsafe_or_low_quality_analyzer_output_is_rejected(overrides, reason):
    with patch(
        "services.analyzer_service.analyze_multi_tf",
        return_value={"۱۵ دقیقه": good_result(**overrides)},
    ):
        report = analyze_bot_symbol("BTCUSDT", timeframes=["۱۵ دقیقه"])

    assert report["candidate_count"] == 0
    assert report["rejected"][0]["reason"] == reason
    if reason == "no_directional_signal":
        engine = report["rejected"][0]["engine"]
        assert engine["direction"] == "neutral"
        assert engine["signal"] == "NEUTRAL"
        assert engine["score"] == 0.08
        assert engine["adx"] == 14.2
        assert engine["votes_long"] == 2
        assert engine["required_votes"] == 3
        assert engine["thresholds_used"]["min_adx"] == 18


def test_adapter_derives_three_targets_when_analyzer_only_returns_final_tp():
    with patch(
        "services.analyzer_service.analyze_multi_tf",
        return_value={"۱۵ دقیقه": good_result(tp_levels=None)},
    ):
        report = analyze_bot_symbol("BTCUSDT", timeframes=["۱۵ دقیقه"])

    assert report["candidate_count"] == 1
    candidate = report["candidates"][0]
    assert candidate["take_profit_levels_source"] == "derived_from_analyzer_final_target"
    levels = candidate["take_profit_levels"]
    assert levels["tp1"] == pytest.approx(103.96)
    assert levels["tp2"] == pytest.approx(107.92)
    assert levels["tp3"] == 112.0


def test_adapter_replaces_malformed_tp_ladder_with_valid_final_target_ladder():
    with patch(
        "services.analyzer_service.analyze_multi_tf",
        return_value={
            "۱ ساعت": good_result(
                tp_levels={"tp1": 120, "tp2": 108, "tp3": 112}
            )
        },
    ):
        report = analyze_bot_symbol("BTCUSDT", timeframes=["۱ ساعت"])

    assert report["candidate_count"] == 1
    candidate = report["candidates"][0]
    assert candidate["take_profit_levels_source"] == "derived_from_analyzer_final_target"
    assert candidate["take_profit_levels"]["tp1"] < candidate["take_profit_levels"]["tp2"] < candidate["take_profit_levels"]["tp3"]


def test_short_geometry_is_validated():
    with patch(
        "services.analyzer_service.analyze_multi_tf",
        return_value={
            "۱ ساعت": good_result(
                direction="short", signal="SHORT", price=100, sl=105, tp=90
            )
        },
    ):
        report = analyze_bot_symbol("ETHUSDT", timeframes=["۱ ساعت"])

    assert report["candidate_count"] == 1
    assert report["candidates"][0]["direction"] == "short"


def test_invalid_input_rejected_before_analyzer_call():
    with pytest.raises(ValueError):
        analyze_bot_symbol("", timeframes=["۱۵ دقیقه"])
    with pytest.raises(ValueError):
        analyze_bot_symbol("BTCUSDT", timeframes=[])
    with pytest.raises(ValueError):
        analyze_bot_symbol("BTCUSDT", timeframes=["۱۵ دقیقه"], risk_profile="wild")



def test_multi_timeframe_cache_isolated_by_requested_timeframes():
    import services.analyzer_service as analyzer_service

    analyzer_service._multi_cache.clear()
    try:
        with patch(
            "services.analyzer_service._compute_multi_tf",
            side_effect=[
                {"۱۵ دقیقه": {"marker": "15m"}},
                {"۱ ساعت": {"marker": "1h"}},
            ],
        ) as compute:
            fifteen = analyzer_service.analyze_multi_tf(
                ticker="BTCUSDT",
                source="nobitex",
                tf_list=["۱۵ دقیقه"],
                market_type="futures",
                risk_profile="conservative",
                strategy="swing",
            )
            hourly = analyzer_service.analyze_multi_tf(
                ticker="BTCUSDT",
                source="nobitex",
                tf_list=["۱ ساعت"],
                market_type="futures",
                risk_profile="conservative",
                strategy="swing",
            )
            fifteen_cached = analyzer_service.analyze_multi_tf(
                ticker="BTCUSDT",
                source="nobitex",
                tf_list=["۱۵ دقیقه"],
                market_type="futures",
                risk_profile="conservative",
                strategy="swing",
            )

        assert fifteen == {"۱۵ دقیقه": {"marker": "15m"}}
        assert hourly == {"۱ ساعت": {"marker": "1h"}}
        assert fifteen_cached == fifteen
        assert compute.call_count == 2
    finally:
        analyzer_service._multi_cache.clear()



def test_missing_analyzer_result_keeps_requested_market_context():
    with patch(
        "services.analyzer_service.analyze_multi_tf",
        return_value={},
    ):
        report = analyze_bot_symbol(
            "BTC-USD",
            timeframes=["۱۵ دقیقه", "۱ ساعت"],
            risk_profile="conservative",
            strategy="swing",
        )

    assert report["candidate_count"] == 0
    assert len(report["rejected"]) == 2
    for row in report["rejected"]:
        assert row["reason"] == "analysis_unavailable"
        assert row["engine"]["ticker"] == "BTC-USD"
        assert row["engine"]["source_requested"] == "nobitex"
        assert row["engine"]["market_type"] == "futures"
        assert row["engine"]["risk_profile"] == "conservative"
        assert row["engine"]["strategy"] == "swing"
        assert row["engine"]["analysis_result_missing"] is True


def test_fee_assumptions_do_not_discard_directional_trademun_signal():
    with patch(
        "services.analyzer_service.analyze_multi_tf",
        return_value={
            "۱۵ دقیقه": good_result(
                is_worthwhile=False,
                timeframe_viable=False,
                rr_net=-0.25,
            )
        },
    ):
        report = analyze_bot_symbol("BTCUSDT", timeframes=["۱۵ دقیقه"])

    assert report["candidate_count"] == 1
    candidate = report["candidates"][0]
    assert candidate["rr_gross"] == 2.4
    assert candidate["rr_net"] == -0.25
    assert candidate["is_worthwhile"] is False
    assert candidate["timeframe_viable"] is False


@pytest.mark.parametrize("invalid_rr_net", [float("inf"), float("nan"), True])
def test_invalid_cost_adjusted_rr_is_not_used_as_a_candidate_gate(invalid_rr_net):
    with patch(
        "services.analyzer_service.analyze_multi_tf",
        return_value={"۱۵ دقیقه": good_result(rr_net=invalid_rr_net)},
    ):
        report = analyze_bot_symbol("BTCUSDT", timeframes=["۱۵ دقیقه"])

    assert report["candidate_count"] == 1
    assert report["candidates"][0]["rr_net"] is None


def test_candidate_entry_uses_signal_reference_not_refreshed_display_quote():
    with patch(
        "services.analyzer_service.analyze_multi_tf",
        return_value={
            "۱۵ دقیقه": good_result(price=110.0, signal_entry_price=100.0)
        },
    ):
        report = analyze_bot_symbol("BTCUSDT", timeframes=["۱۵ دقیقه"])

    assert report["candidate_count"] == 1
    assert report["candidates"][0]["price"] == 100.0

@pytest.mark.parametrize("timeframe", ["۱ دقیقه", "روزانه", "۴ ساعت"])
def test_adapter_rejects_locked_or_unsupported_bot_timeframes_before_analyzer_call(timeframe):
    with patch(
        "services.analyzer_service.analyze_multi_tf",
        side_effect=AssertionError("unsupported timeframe must not reach analyzer"),
    ):
        with pytest.raises(ValueError, match="unsupported bot timeframe"):
            analyze_bot_symbol("BTCUSDT", timeframes=[timeframe])

def test_candidate_is_rejected_below_shared_swing_quality_threshold():
    with patch(
        "services.analyzer_service.analyze_multi_tf",
        return_value={"۱۵ دقیقه": good_result(confidence=39, trade_quality_score=39)},
    ):
        report = analyze_bot_symbol("BTCUSDT", timeframes=["۱۵ دقیقه"])

    assert report["candidate_count"] == 0
    assert report["rejected"][0]["reason"] == "trade_quality_score_below_minimum"
    assert report["rejected"][0]["engine"]["minimum_trade_quality_score"] == 40


def test_canonical_trade_quality_score_takes_precedence_over_legacy_confidence():
    with patch(
        "services.analyzer_service.analyze_multi_tf",
        return_value={"۱۵ دقیقه": good_result(confidence=90, trade_quality_score=39)},
    ):
        report = analyze_bot_symbol("BTCUSDT", timeframes=["۱۵ دقیقه"])

    assert report["candidate_count"] == 0
    assert report["rejected"][0]["reason"] == "trade_quality_score_below_minimum"


def test_candidate_is_rejected_when_direction_exists_but_signal_is_not_active():
    with patch(
        "services.analyzer_service.analyze_multi_tf",
        return_value={"۱۵ دقیقه": good_result(signal="در حال تشکیل")},
    ):
        report = analyze_bot_symbol("BTCUSDT", timeframes=["۱۵ دقیقه"])

    assert report["candidate_count"] == 0
    assert report["rejected"][0]["reason"] == "signal_not_active"


def test_candidate_exposes_the_same_canonical_quality_score():
    with patch(
        "services.analyzer_service.analyze_multi_tf",
        return_value={"۱۵ دقیقه": good_result(confidence=82, trade_quality_score=82)},
    ):
        report = analyze_bot_symbol("BTCUSDT", timeframes=["۱۵ دقیقه"])

    candidate = report["candidates"][0]
    assert candidate["trade_quality_score"] == 82
    assert candidate["confidence"] == 82


def test_swing_candidate_is_rejected_when_higher_timeframes_are_not_aligned():
    with patch(
        "services.analyzer_service.analyze_multi_tf",
        return_value={
            "۱۵ دقیقه": good_result(
                multi_tf_ok=False,
                multi_tf_info="تأیید 0 از 2 تایم‌فریم بالاتر",
            )
        },
    ):
        report = analyze_bot_symbol("BTCUSDT", timeframes=["۱۵ دقیقه"])

    assert report["candidate_count"] == 0
    assert report["rejected"][0]["reason"] == "multi_timeframe_not_aligned"
    assert report["rejected"][0]["engine"]["multi_tf_ok"] is False