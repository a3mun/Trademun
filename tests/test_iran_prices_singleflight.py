import threading
import time
from concurrent.futures import ThreadPoolExecutor

from services import data_service


class _MemoryCache:
    def __init__(self):
        self.values = {}

    def get(self, key):
        return self.values.get(key)

    def set(self, key, value, _ttl):
        self.values[key] = value


def test_iran_prices_cache_miss_is_single_flight_and_returns_copies(monkeypatch):
    cache = _MemoryCache()
    lock = threading.Lock()
    calls = 0
    calls_lock = threading.Lock()

    def fetch():
        nonlocal calls
        with calls_lock:
            calls += 1
        time.sleep(0.05)
        return {"prices": {"dollar": 70000}, "source": "test", "timestamp": "12:00:00"}

    monkeypatch.setattr(data_service, "data_cache", cache)
    monkeypatch.setattr(data_service, "key_lock", lambda _key: lock)
    monkeypatch.setattr(data_service, "fetch_iran_prices", fetch)

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(lambda _index: data_service.get_iran_prices(), range(8)))

    assert calls == 1
    results[0]["prices"]["dollar"] = 1
    assert results[1]["prices"]["dollar"] == 70000
