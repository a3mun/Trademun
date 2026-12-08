import time

from services import cache


def test_cleanup_expired_caches_preserves_live_entries():
    cache.data_cache.clear()
    cache.analysis_cache.clear()
    cache.quote_cache.clear()
    cache._negative_cache.clear()
    cache._permanent_negative.clear()

    cache.data_cache.set("expired", {"x": 1}, ttl=-1)
    cache.data_cache.set("live", {"x": 2}, ttl=60)
    cache.analysis_cache.set("expired", "old", ttl=-1)
    cache.quote_cache.set("live", "fresh", ttl=60)
    cache.set_negative("expired-negative", ttl=-1, permanent=True)
    cache.set_negative("live-negative", ttl=60, permanent=True)

    report = cache.cleanup_expired_caches()

    assert report["total_removed"] == 3
    assert cache.data_cache.get("live") == {"x": 2}
    assert cache.quote_cache.get("live") == "fresh"
    assert cache.data_cache.get("expired") is None
    assert cache.analysis_cache.get("expired") is None
    assert cache.get_negative("expired-negative") is False
    assert cache.get_negative("live-negative") is True
    assert cache.is_permanent_failure("live-negative")
    assert not cache.is_permanent_failure("expired-negative")
