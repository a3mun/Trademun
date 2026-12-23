from api import deps


def test_rate_limit_bucket_cache_has_a_hard_size_bound(monkeypatch):
    deps._buckets.clear()
    monkeypatch.setattr(deps, "_MAX_RATE_LIMIT_BUCKETS", 2)

    deps.rate_limit("scope:ip-a", limit=10)
    deps.rate_limit("scope:ip-b", limit=10)
    deps.rate_limit("scope:ip-c", limit=10)

    assert len(deps._buckets) == 2
    assert "scope:ip-a" not in deps._buckets
    deps._buckets.clear()
