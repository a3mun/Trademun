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
