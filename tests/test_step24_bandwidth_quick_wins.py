from datetime import datetime, timedelta, timezone
from pathlib import Path

from core import nobitex_fetcher, nobitex_ws


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_step24_nobitex_rest_headers_declare_gzip():
    assert nobitex_fetcher.HEADERS.get("Accept-Encoding") == "gzip, deflate"
    source = (REPO_ROOT / "core" / "nobitex_ws.py").read_text(encoding="utf-8")
    assert '"Accept-Encoding": "gzip, deflate"' in source
    assert nobitex_ws.NOBITEX_REST_ORDERBOOK_STALE_SECONDS == 15.0
    assert nobitex_ws.NOBITEX_REST_ORDERBOOK_REFRESH_SECONDS == 5.0


def test_step24_nobitex_quiet_bootstrapped_book_skips_bulk_rest(monkeypatch):
    calls = []

    def fake_get(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("Should not call bulk REST orderbook for 8s-old bootstrapped book")

    monkeypatch.setattr(nobitex_ws.requests, "get", fake_get)
    ticker = "BTC-USD"
    now = datetime.now(timezone.utc)
    with nobitex_ws._nobitex_cache_lock:
        orig_obs = nobitex_ws._nobitex_book_observed_at.get(ticker)
        orig_src = nobitex_ws._nobitex_book_timestamp_sources.get(ticker)
        nobitex_ws._nobitex_book_observed_at[ticker] = now - timedelta(seconds=8)
        nobitex_ws._nobitex_book_timestamp_sources[ticker] = "exchange_last_update"
    try:
        result = nobitex_ws.refresh_nobitex_orderbooks_rest(symbols=["BTCUSDT"])
        assert result["status"] == "books_fresh"
        assert calls == []
    finally:
        with nobitex_ws._nobitex_cache_lock:
            if orig_obs is None:
                nobitex_ws._nobitex_book_observed_at.pop(ticker, None)
            else:
                nobitex_ws._nobitex_book_observed_at[ticker] = orig_obs
            if orig_src is None:
                nobitex_ws._nobitex_book_timestamp_sources.pop(ticker, None)
            else:
                nobitex_ws._nobitex_book_timestamp_sources[ticker] = orig_src


def test_step24_frontend_use_data_loop_skips_hidden_tab_polling():
    hook = (REPO_ROOT / "frontend" / "src" / "lib" / "hooks" / "useDataLoop.ts").read_text(encoding="utf-8")
    assert 'document.visibilityState === "hidden"' in hook
