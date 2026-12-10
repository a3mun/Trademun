from types import SimpleNamespace

from services import analyzer_service


def _fallback_output():
    return {
        "source": "tabdeal",
        "source_requested": "tabdeal",
        "source_used": "nobitex",
        "is_fallback": True,
        "signal": "LONG",
        "direction": "long",
        "confidence": 84,
        "sl": 90.0,
        "tp": 120.0,
        "rr": 2.0,
        "tp_levels": {"tp1": 110.0, "tp2": 115.0, "tp3": 120.0},
    }


def test_tabdeal_fallback_suppresses_signal_without_active_nobitex_record(monkeypatch):
    monkeypatch.setattr(analyzer_service, "_find_active_nobitex_signal", lambda **kwargs: None)

    result = analyzer_service._apply_tabdeal_signal_guard(
        _fallback_output(),
        ticker="BTC-USD",
        tf_name="روزانه",
        market_type="futures",
        risk_profile="aggressive",
        strategy="swing",
    )

    assert result["fallback_signal_available"] is False
    assert result["direction"] == "neutral"
    assert result["confidence"] == 0
    assert result["signal"] == "در نوبیتکس سیگنال فعالی وجود ندارد"
    assert result["sl"] is None
    assert result["tp"] is None
    assert result["tp_levels"] is None


def test_tabdeal_fallback_uses_exact_active_nobitex_record(monkeypatch):
    record = SimpleNamespace(
        signal="SHORT",
        direction="short",
        confidence=76,
        consensus="bearish",
        regime="trend",
        price=100.0,
        sl=108.0,
        tp=88.0,
        rr=1.5,
        tp_levels_json='{"tp1": 96, "tp2": 92, "tp3": 88}',
        suggested_entry=99.5,
        suggested_entry_method="limit",
        suggested_entry_distance_pct=0.5,
        rr_net=1.2,
        fee_pct=0.1,
        fee_ratio=0.2,
        breakeven_pct=0.3,
        is_worthwhile=True,
        timeframe_viable=True,
        rr_decay_pct=0.0,
        execution_cost_json='{"total_pct": 0.2}',
        sl_tp_type="SHORT",
    )
    monkeypatch.setattr(analyzer_service, "_find_active_nobitex_signal", lambda **kwargs: record)

    result = analyzer_service._apply_tabdeal_signal_guard(
        _fallback_output(),
        ticker="BTC-USD",
        tf_name="روزانه",
        market_type="futures",
        risk_profile="aggressive",
        strategy="swing",
    )

    assert result["fallback_signal_available"] is True
    assert result["signal"] == "SHORT"
    assert result["direction"] == "short"
    assert result["confidence"] == 76
    assert result["price"] == 100.0
    assert result["tp_levels"] == {"tp1": 96, "tp2": 92, "tp3": 88}
    assert result["execution_cost"] == {"total_pct": 0.2}


def test_non_tabdeal_analysis_is_not_changed(monkeypatch):
    monkeypatch.setattr(
        analyzer_service,
        "_find_active_nobitex_signal",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("DB lookup must not run")),
    )
    output = {
        "source": "nobitex",
        "source_requested": "nobitex",
        "source_used": "nobitex",
        "is_fallback": False,
        "signal": "LONG",
        "direction": "long",
        "confidence": 80,
    }

    result = analyzer_service._apply_tabdeal_signal_guard(
        output,
        ticker="BTC-USD",
        tf_name="روزانه",
        market_type="futures",
        risk_profile="aggressive",
        strategy="swing",
    )

    assert result is output
    assert result["direction"] == "long"
