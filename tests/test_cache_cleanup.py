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



def test_ttl_cache_is_thread_safe_under_concurrent_set_get_and_purge():
    from concurrent.futures import ThreadPoolExecutor

    local_cache = cache.TTLCache(max_size=32)

    def worker(index):
        for step in range(200):
            key = f"key-{(index + step) % 48}"
            local_cache.set(key, (index, step), ttl=30)
            local_cache.get(key)
            local_cache.purge_expired()
            local_cache.size()

    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(worker, range(12)))

    assert local_cache.size() <= 32


def test_single_flight_lock_registry_keeps_stable_bounded_lock_identity():
    first = cache.key_lock("same-analysis-key")
    second = cache.key_lock("same-analysis-key")
    assert first is second
    with first:
        assert cache._key_locks["same-analysis-key"] is first
    assert len(cache._key_locks) <= cache._MAX_KEY_LOCKS
