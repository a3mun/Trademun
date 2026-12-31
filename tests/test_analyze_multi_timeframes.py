import threading
import time

from core.contracts import TF_NAMES
import services.analyzer_service as analyzer_service


def test_multi_timeframe_analysis_uses_strategy_timeframes_and_bounded_workers(monkeypatch):
    active = 0
    max_active = 0
    guard = threading.Lock()

    def fake_analyze(*, ticker, source, tf_name, **_kwargs):
        nonlocal active, max_active
        with guard:
            active += 1
            max_active = max(max_active, active)
        try:
            time.sleep(0.01)
            return {"ticker": ticker, "timeframe": tf_name, "close_series": []}
        finally:
            with guard:
                active -= 1

    monkeypatch.setattr(analyzer_service, "analyze", fake_analyze)

    expected_by_strategy = {
        "scalp": ["۱ دقیقه", "۵ دقیقه"],
        "swing": list(TF_NAMES),
        "position": ["۳۰ دقیقه", "۱ ساعت", "روزانه"],
    }
    for strategy, expected in expected_by_strategy.items():
        result = analyzer_service._compute_multi_tf(
            ticker="BTCUSDT",
            source="nobitex",
            tf_list=None,
            market_type="futures",
            risk_profile="aggressive",
            strategy=strategy,
        )
        assert list(result) == expected

    assert max_active <= 2


def test_multi_timeframe_analysis_prioritizes_requested_main_timeframe(monkeypatch):
    monkeypatch.setattr(
        analyzer_service,
        "analyze",
        lambda *, ticker, source, tf_name, **_kwargs: {
            "ticker": ticker,
            "timeframe": tf_name,
            "close_series": [],
        },
    )

    result = analyzer_service._compute_multi_tf(
        ticker="BTCUSDT",
        source="nobitex",
        tf_list=None,
        market_type="futures",
        risk_profile="aggressive",
        strategy="swing",
        main_tf="۳۰ دقیقه",
    )

    assert list(result)[0] == "۳۰ دقیقه"
    assert set(result) == set(TF_NAMES)

def _quality_result(
    tf,
    *,
    score=60,
    direction="long",
    signal="LONG",
    strategy="swing",
):
    return {
        "timeframe": tf,
        "strategy": strategy,
        "risk_profile": "aggressive",
        "market_type": "futures",
        "direction": direction,
        "signal": signal,
        "confidence": score,
        "trade_quality_score": score,
        "trade_quality_score_base": score,
        "confidence_tier": "normal",
        "is_golden": False,
        "allow_short": True,
        "is_boring_market": False,
        "sl": 90.0,
        "tp": 120.0,
        "rr": 2.0,
        "tp_levels": {"tp1": 110.0},
        "sl_tp_type": direction,
        "groups": {},
        "is_worthwhile": True,
        "explanation": "original explanation",
        "action_fa": "original action",
        "multi_tf_info": "بدون بررسی",
        "multi_tf_ok": True,
    }


def test_swing_alignment_accepts_one_confirming_higher_timeframe():
    results = {
        "۳۰ دقیقه": _quality_result("۳۰ دقیقه", score=60),
        "۱ ساعت": _quality_result("۱ ساعت", score=70),
    }

    analyzer_service._apply_multi_tf_quality_scores(results, "swing")

    main = results["۳۰ دقیقه"]
    assert main["trade_quality_score_base"] == 60
    assert main["trade_quality_score"] == 69
    assert main["confidence"] == 69
    assert main["multi_tf_ok"] is True
    assert main["signal"] == "LONG"
    assert main["multi_tf_info"] == "تأیید 1 از 1 تایم‌فریم بالاتر"


def test_swing_alignment_counts_all_higher_timeframes_once():
    results = {
        "۳۰ دقیقه": _quality_result("۳۰ دقیقه", score=60),
        "۱ ساعت": _quality_result("۱ ساعت", score=70),
        "روزانه": _quality_result(
            "روزانه", score=35, direction="neutral", signal="NEUTRAL"
        ),
    }

    analyzer_service._apply_multi_tf_quality_scores(results, "swing")

    main = results["۳۰ دقیقه"]
    assert main["trade_quality_score"] == 58
    assert main["confidence"] == 58
    assert main["multi_tf_ok"] is False
    assert main["multi_tf_info"] == "تأیید 1 از 2 تایم‌فریم بالاتر"


def test_daily_swing_analysis_does_not_treat_hourly_as_higher():
    results = {
        "روزانه": _quality_result("روزانه", score=60),
        "۱ ساعت": _quality_result(
            "۱ ساعت", score=70, direction="short", signal="SHORT"
        ),
    }

    analyzer_service._apply_multi_tf_quality_scores(results, "swing")

    daily = results["روزانه"]
    assert daily["trade_quality_score"] == 60
    assert daily["confidence"] == 60
    assert daily["multi_tf_ok"] is True
    assert daily["multi_tf_info"] == "بدون تایم‌فریم بالاتر"


def test_conflicting_higher_timeframes_adjust_shared_score_but_preserve_signal_plan():
    results = {
        "۳۰ دقیقه": _quality_result("۳۰ دقیقه", score=50),
        "۱ ساعت": _quality_result(
            "۱ ساعت", score=55, direction="short", signal="SHORT"
        ),
        "روزانه": _quality_result(
            "روزانه", score=55, direction="short", signal="SHORT"
        ),
    }

    analyzer_service._apply_multi_tf_quality_scores(results, "swing")

    main = results["۳۰ دقیقه"]
    assert main["trade_quality_score"] == 33
    assert main["signal"] == "LONG"
    assert main["sl"] == 90.0
    assert main["tp"] == 120.0
    assert main["tp_levels"] == {"tp1": 110.0}
    assert main["is_worthwhile"] is True
    assert main["explanation"] == "original explanation"
    assert main["action_fa"] == "original action"
    assert main["multi_tf_ok"] is False


def test_higher_timeframe_agreement_does_not_promote_neutral_signal():
    results = {
        "۳۰ دقیقه": _quality_result(
            "۳۰ دقیقه", score=35, direction="long", signal="در حال تشکیل"
        ),
        "۱ ساعت": _quality_result("۱ ساعت", score=70),
        "روزانه": _quality_result("روزانه", score=70),
    }

    analyzer_service._apply_multi_tf_quality_scores(results, "swing")

    main = results["۳۰ دقیقه"]
    assert main["trade_quality_score"] == 35
    assert main["signal"] == "در حال تشکیل"


def test_multi_timeframe_quality_does_not_change_scalp():
    results = {
        "۵ دقیقه": _quality_result(
            "۵ دقیقه", score=70, strategy="scalp"
        ),
        "۱ ساعت": _quality_result("۱ ساعت", score=70, strategy="scalp"),
    }

    analyzer_service._apply_multi_tf_quality_scores(results, "scalp")

    assert results["۵ دقیقه"]["trade_quality_score"] == 70
    assert results["۵ دقیقه"]["multi_tf_info"] == "بدون بررسی"

def test_swing_alignment_score_is_independent_of_result_order():
    first_order = {
        "۳۰ دقیقه": _quality_result("۳۰ دقیقه", score=70),
        "۱ ساعت": _quality_result("۱ ساعت", score=45),
        "روزانه": _quality_result(
            "روزانه", score=70, direction="short", signal="SHORT"
        ),
    }
    reverse_order = {
        "روزانه": _quality_result(
            "روزانه", score=70, direction="short", signal="SHORT"
        ),
        "۱ ساعت": _quality_result("۱ ساعت", score=45),
        "۳۰ دقیقه": _quality_result("۳۰ دقیقه", score=70),
    }

    analyzer_service._apply_multi_tf_quality_scores(first_order, "swing")
    analyzer_service._apply_multi_tf_quality_scores(reverse_order, "swing")

    assert first_order["۳۰ دقیقه"]["trade_quality_score"] == 68
    assert (
        first_order["۳۰ دقیقه"]["trade_quality_score"]
        == reverse_order["۳۰ دقیقه"]["trade_quality_score"]
    )
