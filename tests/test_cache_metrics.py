from api.cache_metrics import record_shared_cache_access, take_shared_cache_metrics_snapshot


def test_shared_cache_metrics_are_aggregated_and_emitted_only_after_five_minutes(monkeypatch):
    import api.cache_metrics as metrics
    from collections import defaultdict

    with metrics._LOCK:
        metrics._counters.clear()
    monkeypatch.setattr(metrics, "_window_started", 100.0)
    record_shared_cache_access(
        "multi_timeframe", outcome="hit", lock_wait_ms=2,
        lookup_ms=4, payload_bytes=100,
    )
    record_shared_cache_access(
        "multi_timeframe", outcome="miss", lock_wait_ms=3,
        lookup_ms=5, compute_ms=20, write_ms=6, payload_bytes=300,
    )

    assert take_shared_cache_metrics_snapshot(now_monotonic=399.0) is None
    snapshot = take_shared_cache_metrics_snapshot(now_monotonic=400.0)

    assert snapshot["multi_timeframe"]["lookups"] == 2
    assert snapshot["multi_timeframe"]["hits"] == 1
    assert snapshot["multi_timeframe"]["misses"] == 1
    assert snapshot["multi_timeframe"]["hit_rate_pct"] == 50.0
    assert snapshot["multi_timeframe"]["avg_payload_bytes"] == 200
    assert snapshot["multi_timeframe"]["max_payload_bytes"] == 300
    assert take_shared_cache_metrics_snapshot(now_monotonic=401.0) is None
