import json
import time
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

from core import nobitex_ws
from services import data_service


def test_step25_calm_symbol_fresh_ws_orderbook_mid_accepted():
    now = datetime.now(timezone.utc)
    stale_trade = now - timedelta(seconds=60)
    snapshot = {
        "price": 100.0,
        "price_observed_at": stale_trade.isoformat(),
        "price_timestamp_source": "exchange_trade_time",
        "book_observed_at": now.isoformat(),
        "book_timestamp_source": "exchange_last_update",
        "best_bid": 100.2,
        "best_ask": 100.6,
        "mid": 100.4,
    }
    with patch("core.nobitex_ws.get_nobitex_price_snapshot", return_value=snapshot), patch(
        "core.nobitex_ws.get_nobitex_stats", return_value={"dayChange": "2.5"}
    ):
        quote = data_service.get_fresh_nobitex_ws_orderbook_quote("BTC-USD")

    assert quote is not None
    assert quote["price"] == 100.4
    assert quote["best_bid"] == 100.2
    assert quote["best_ask"] == 100.6
    assert quote["price_type"] == "orderbook_mid"
    assert quote["source"] == "nobitex_ws_orderbook"
    assert quote["is_stale"] is False


def test_step25_stale_ws_orderbook_returns_none_for_immediate_fallback():
    stale_book = datetime.now(timezone.utc) - timedelta(seconds=20)
    snapshot = {
        "price": 100.0,
        "book_observed_at": stale_book.isoformat(),
        "book_timestamp_source": "exchange_last_update",
        "best_bid": 100.2,
        "best_ask": 100.6,
    }
    with patch("core.nobitex_ws.get_nobitex_price_snapshot", return_value=snapshot):
        assert data_service.get_fresh_nobitex_ws_orderbook_quote("BTC-USD") is None


def test_step25_shared_snapshot_roundtrip_and_skips_duplicate_rest(tmp_path, monkeypatch):
    snap_path = tmp_path / "shared_nobitex_orderbook.json"
    monkeypatch.setattr(nobitex_ws, "NOBITEX_SHARED_ORDERBOOK_SNAPSHOT_PATH", snap_path)
    monkeypatch.setattr(nobitex_ws, "_nobitex_rest_refresh_last_attempt", 0.0)

    now_ms = int(time.time() * 1000)
    payload = {
        "status": "ok",
        "BTCUSDT": {
            "lastUpdate": now_ms,
            "bids": [["60000", "1"]],
            "asks": [["60010", "1"]],
        },
    }
    nobitex_ws._write_shared_orderbook_snapshot(payload)
    assert nobitex_ws._read_shared_orderbook_snapshot() == payload

    def fail_get(*args, **kwargs):
        raise AssertionError("Should reuse fresh shared snapshot instead of calling REST")

    monkeypatch.setattr(nobitex_ws.requests, "get", fail_get)
    ticker = "BTC-USD"
    with nobitex_ws._nobitex_cache_lock:
        orig_obs = nobitex_ws._nobitex_book_observed_at.pop(ticker, None)
        orig_src = nobitex_ws._nobitex_book_timestamp_sources.pop(ticker, None)
    try:
        with patch.object(nobitex_ws, "_process_publication") as mock_process:
            result = nobitex_ws.refresh_nobitex_orderbooks_rest(symbols=["BTCUSDT"])
            assert result["status"] == "ok"
            assert result["requested"] == 1
            mock_process.assert_called_once()
            assert mock_process.call_args.kwargs.get("transport_source") == "rest_snapshot"
    finally:
        with nobitex_ws._nobitex_cache_lock:
            if orig_obs is not None:
                nobitex_ws._nobitex_book_observed_at[ticker] = orig_obs
            if orig_src is not None:
                nobitex_ws._nobitex_book_timestamp_sources[ticker] = orig_src


def test_step25_stale_or_corrupt_shared_snapshot_falls_back_to_rest(tmp_path, monkeypatch):
    snap_path = tmp_path / "shared_nobitex_orderbook.json"
    monkeypatch.setattr(nobitex_ws, "NOBITEX_SHARED_ORDERBOOK_SNAPSHOT_PATH", snap_path)
    monkeypatch.setattr(nobitex_ws, "_nobitex_rest_refresh_last_attempt", 0.0)

    # Corrupt file returns None
    snap_path.write_text("{not-json", encoding="utf-8")
    assert nobitex_ws._read_shared_orderbook_snapshot() is None

    # Stale file returns None and falls back to REST
    snap_path.write_text(
        json.dumps({"written_at_epoch": time.time() - 30.0, "payload": {"status": "ok"}}),
        encoding="utf-8",
    )
    assert nobitex_ws._read_shared_orderbook_snapshot() is None

    fake_resp = MagicMock()
    fake_resp.json.return_value = {"status": "ok", "BTCUSDT": {"lastUpdate": int(time.time() * 1000), "bids": [["60000", "1"]], "asks": [["60010", "1"]]}}
    fake_resp.raise_for_status.return_value = None
    ticker = "BTC-USD"
    with nobitex_ws._nobitex_cache_lock:
        orig_obs = nobitex_ws._nobitex_book_observed_at.pop(ticker, None)
        orig_src = nobitex_ws._nobitex_book_timestamp_sources.pop(ticker, None)
    try:
        with patch.object(nobitex_ws.requests, "get", return_value=fake_resp) as mock_get, patch.object(
            nobitex_ws, "_process_publication"
        ):
            result = nobitex_ws.refresh_nobitex_orderbooks_rest(symbols=["BTCUSDT"])
            assert result["status"] == "ok"
            mock_get.assert_called_once()
    finally:
        with nobitex_ws._nobitex_cache_lock:
            if orig_obs is not None:
                nobitex_ws._nobitex_book_observed_at[ticker] = orig_obs
            if orig_src is not None:
                nobitex_ws._nobitex_book_timestamp_sources[ticker] = orig_src
