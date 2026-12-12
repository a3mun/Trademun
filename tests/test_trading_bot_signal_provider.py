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
        "sl": 95.0,
        "tp": 112.0,
        "rr_net": 1.8,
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
        risk_profile="conservative",
        strategy="swing",
    )
    assert report["candidate_count"] == 1
    assert report["candidates"][0]["rr_net"] == 1.8
    assert report["execution_authorized"] is False
    assert report["candidates"][0]["execution_authorized"] is False


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"is_fallback": True}, "fallback_data"),
        ({"is_worthwhile": False}, "not_worthwhile_after_costs"),
        ({"timeframe_viable": False}, "timeframe_not_viable"),
        ({"rr_net": 0}, "non_positive_net_rr"),
        ({"direction": "neutral"}, "no_directional_signal"),
        ({"sl": 105}, "invalid_long_geometry"),
        ({"price": float("inf")}, "invalid_trade_levels"),
        ({"sl": float("nan")}, "invalid_trade_levels"),
        ({"tp": True}, "invalid_trade_levels"),
        ({"rr_net": float("inf")}, "non_positive_net_rr"),
        ({"rr_net": True}, "non_positive_net_rr"),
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


def test_short_geometry_is_validated():
    with patch(
        "services.analyzer_service.analyze_multi_tf",
        return_value={
            "۱ ساعت": good_result(
                direction="short", price=100, sl=105, tp=90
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
