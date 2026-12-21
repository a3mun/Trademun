from api import request_metrics as metrics
from api import deps


def test_last_seen_persistence_is_throttled_per_user():
    metrics._last_seen_write_at.clear()

    assert metrics.should_persist_last_seen("user-a", now=100.0) is True
    assert metrics._should_persist_last_seen("user-a", now=159.9) is False
    assert metrics._should_persist_last_seen("user-a", now=160.0) is True


def test_last_seen_throttle_is_independent_between_users():
    metrics._last_seen_write_at.clear()

    assert metrics._should_persist_last_seen("user-a", now=100.0) is True
    assert metrics._should_persist_last_seen("user-b", now=100.0) is True
    assert metrics._should_persist_last_seen("user-a", now=101.0) is False


def test_last_seen_throttle_cache_has_a_hard_size_bound(monkeypatch):
    metrics._last_seen_write_at.clear()
    monkeypatch.setattr(metrics, "LAST_SEEN_CACHE_MAX_ENTRIES", 2)

    assert metrics._should_persist_last_seen("user-a", now=100.0) is True
    assert metrics._should_persist_last_seen("user-b", now=101.0) is True
    assert metrics._should_persist_last_seen("user-c", now=102.0) is True

    assert len(metrics._last_seen_write_at) == 2
    assert "user-a" not in metrics._last_seen_write_at


def test_rate_limit_bucket_cache_has_a_hard_size_bound(monkeypatch):
    deps._buckets.clear()
    monkeypatch.setattr(deps, "_MAX_RATE_LIMIT_BUCKETS", 2)

    deps.rate_limit("scope:ip-a", limit=10)
    deps.rate_limit("scope:ip-b", limit=10)
    deps.rate_limit("scope:ip-c", limit=10)

    assert len(deps._buckets) == 2
    assert "scope:ip-a" not in deps._buckets
    deps._buckets.clear()
