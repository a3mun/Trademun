import requests

import core.forex_fetcher as forex_fetcher
import core.forex_symbols as forex_symbols
import core.forex_ws as forex_ws
import services.data_service as data_service
from services.cache import clear_negative, quote_cache


def test_fetch_quote_forex_no_double_fallback_and_negative_cache(monkeypatch):
    ticker_calls = 0
    fallback_calls = 0

    def fake_fetch_forex_ticker(ticker):
        nonlocal ticker_calls
        ticker_calls += 1
        return None

    def fake_fetch_quote_by_source(ticker, source):
        nonlocal fallback_calls
        fallback_calls += 1
        raise AssertionError("fetch_quote_by_source should not be called")

    monkeypatch.setattr(forex_ws, "get_forex_price_snapshot", lambda ticker: None)
    monkeypatch.setattr(forex_fetcher, "fetch_forex_ticker", fake_fetch_forex_ticker)
    monkeypatch.setattr(data_service, "fetch_quote_by_source", fake_fetch_quote_by_source)

    quote_cache.clear()
    clear_negative("quote:EUR-USD:forex")

    first = data_service.fetch_quote("EUR-USD", source="forex")
    second = data_service.fetch_quote("EUR-USD", source="forex")

    assert first is None
    assert second is None
    assert ticker_calls == 1
    assert fallback_calls == 0


def test_forex_symbols_uses_failure_ttl_on_fallback(monkeypatch):
    monkeypatch.setattr(forex_symbols, "_CACHE_AT", 0.0)
    monkeypatch.setattr(forex_symbols, "_CACHE_SHARED", ())
    monkeypatch.setattr(forex_symbols, "_CACHE_OK", False)

    def fail_get(*args, **kwargs):
        raise RuntimeError("down")

    monkeypatch.setattr(requests, "get", fail_get)

    symbols = forex_symbols._get_shared_biquote_symbols()

    assert forex_symbols._CACHE_OK is False
    assert isinstance(symbols, tuple)
    assert len(symbols) > 0


def test_forex_ws_caches_reverse_symbol_map(monkeypatch):
    map_calls = 0

    def fake_symbol_map():
        nonlocal map_calls
        map_calls += 1
        return {"BTC-USD": "BTCUSDT", "EUR-USD": "EURUSD"}

    monkeypatch.setattr(forex_ws, "_REVERSE_MAP", {})
    monkeypatch.setattr(forex_ws, "_REVERSE_MAP_AT", 0.0)
    monkeypatch.setattr(forex_ws, "get_global_symbol_map", fake_symbol_map)

    assert forex_ws._biquote_to_standard("BTCUSDT") == "BTC-USD"
    assert forex_ws._biquote_to_standard("EURUSD") == "EUR-USD"
    assert map_calls == 1


def test_forex_fetcher_reuses_thread_local_biquote_client(monkeypatch):
    if hasattr(forex_fetcher._biquote_local, "entry"):
        delattr(forex_fetcher._biquote_local, "entry")

    init_calls = 0

    def fake_biquote():
        nonlocal init_calls
        init_calls += 1
        return object()

    monkeypatch.setattr(forex_fetcher, "Biquote", fake_biquote)

    c1 = forex_fetcher._get_biquote_client()
    c2 = forex_fetcher._get_biquote_client()

    assert c1 is c2
    assert init_calls == 1


def test_forex_ohlcv_transient_failure_is_not_permanently_negative_cached(monkeypatch):
    captured = {}

    def fake_set_negative(key, ttl=None, permanent=False):
        captured["key"] = key
        captured["ttl"] = ttl
        captured["permanent"] = permanent

    monkeypatch.setattr(data_service, "fetch_history_by_source", lambda *args, **kwargs: None)
    monkeypatch.setattr(data_service, "is_valid_nobitex_symbol", lambda ticker: False)
    monkeypatch.setattr(data_service, "set_negative", fake_set_negative)

    data_service.fetch_ohlcv("EUR-USD", "۱۵ دقیقه", source="forex", use_cache=True)

    assert captured["permanent"] is False
    assert captured["ttl"] == data_service.NEGATIVE_TTL_TRANSIENT


def test_forex_fetcher_resets_thread_local_client_on_error(monkeypatch):
    if hasattr(forex_fetcher._biquote_local, "entry"):
        delattr(forex_fetcher._biquote_local, "entry")

    init_calls = 0

    def fake_biquote():
        nonlocal init_calls
        init_calls += 1
        return object()

    monkeypatch.setattr(forex_fetcher, "Biquote", fake_biquote)

    c1 = forex_fetcher._get_biquote_client()
    forex_fetcher._reset_biquote_client()
    c2 = forex_fetcher._get_biquote_client()

    assert c1 is not c2
    assert init_calls == 2
