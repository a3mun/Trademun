from api import main


def test_last_seen_persistence_is_throttled_per_user():
    main._last_seen_write_at.clear()

    assert main._should_persist_last_seen("user-a", now=100.0) is True
    assert main._should_persist_last_seen("user-a", now=159.9) is False
    assert main._should_persist_last_seen("user-a", now=160.0) is True


def test_last_seen_throttle_is_independent_between_users():
    main._last_seen_write_at.clear()

    assert main._should_persist_last_seen("user-a", now=100.0) is True
    assert main._should_persist_last_seen("user-b", now=100.0) is True
    assert main._should_persist_last_seen("user-a", now=101.0) is False


def test_last_seen_throttle_cache_has_a_hard_size_bound(monkeypatch):
    main._last_seen_write_at.clear()
    monkeypatch.setattr(main, "_LAST_SEEN_CACHE_MAX_ENTRIES", 2)

    assert main._should_persist_last_seen("user-a", now=100.0) is True
    assert main._should_persist_last_seen("user-b", now=101.0) is True
    assert main._should_persist_last_seen("user-c", now=102.0) is True

    assert len(main._last_seen_write_at) == 2
    assert "user-a" not in main._last_seen_write_at
