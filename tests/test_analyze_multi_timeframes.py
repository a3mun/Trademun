import threading
import time

from core.contracts import TF_NAMES
import services.analyzer_service as analyzer_service


def test_multi_timeframe_analysis_keeps_all_engine_timeframes_for_every_strategy(monkeypatch):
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

    result = analyzer_service._compute_multi_tf(
        ticker="BTCUSDT",
        source="nobitex",
        tf_list=None,
        market_type="futures",
        risk_profile="aggressive",
        strategy="scalp",
    )

    assert list(result) == list(TF_NAMES)
    assert max_active <= 2
