"""Regression tests for stale WebSocket quote rejection across market sources."""

import time

from core import bitpin_ws, forex_ws, tabdeal_ws, wallex_ws
from services import data_service


def _disable_quote_cache(monkeypatch):
    monkeypatch.setattr(data_service.quote_cache, "get", lambda key: None)
    monkeypatch.setattr(data_service.quote_cache, "set", lambda *args, **kwargs: None)


def _rest_quote(ticker, source):
    return {
        "ticker": ticker,
        "price": 51000.0,
        "change_pct": 0.2,
        "source": source,
    }


def test_fresh_bitpin_ws_quote_is_used(monkeypatch):
    _disable_quote_cache(monkeypatch)
    monkeypatch.setattr(
        bitpin_ws,
        "get_bitpin_price_snapshot",
        lambda ticker: {"price": 50000.0, "observed_at": time.time() - 1},
    )
    monkeypatch.setattr(bitpin_ws, "get_bitpin_stats", lambda ticker: {"change": 0.5})
    monkeypatch.setattr(
        data_service,
        "fetch_quote_by_source",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("REST should not run")),
    )

    quote = data_service.fetch_quote("BTC-USD", "bitpin")

    assert quote["price"] == 50000.0
    assert quote["is_stale"] is False
    assert quote["price_type"] == "ws_update"
    assert quote["age_seconds"] <= 2


def test_stale_bitpin_ws_quote_falls_back_to_rest(monkeypatch):
    _disable_quote_cache(monkeypatch)
    monkeypatch.setattr(
        bitpin_ws,
        "get_bitpin_price_snapshot",
        lambda ticker: {"price": 50000.0, "observed_at": time.time() - 30},
    )
    monkeypatch.setattr(bitpin_ws, "get_bitpin_stats", lambda ticker: {})
    monkeypatch.setattr(data_service, "fetch_quote_by_source", _rest_quote)

    quote = data_service.fetch_quote("BTC-USD", "bitpin")

    assert quote["price"] == 51000.0
    assert quote["is_stale"] is False
    assert quote["price_type"] == "rest_snapshot"


def test_stale_wallex_ws_quote_falls_back_to_rest(monkeypatch):
    _disable_quote_cache(monkeypatch)
    monkeypatch.setattr(
        wallex_ws,
        "get_wallex_price_snapshot",
        lambda ticker: {"price": 50000.0, "observed_at": time.time() - 30},
    )
    monkeypatch.setattr(wallex_ws, "get_wallex_stats", lambda ticker: {})
    monkeypatch.setattr(data_service, "fetch_quote_by_source", _rest_quote)

    quote = data_service.fetch_quote("BTC-USD", "wallex")

    assert quote["price"] == 51000.0
    assert quote["is_stale"] is False
    assert quote["price_type"] == "rest_snapshot"


def test_stale_tabdeal_orderbook_quote_falls_back_to_rest(monkeypatch):
    _disable_quote_cache(monkeypatch)
    monkeypatch.setattr(
        tabdeal_ws,
        "get_tabdeal_price",
        lambda ticker: {"price": 50000.0, "updated_at": time.time() - 10},
    )
    monkeypatch.setattr(
        "core.tabdeal_fetcher.fetch_tabdeal_ticker",
        lambda ticker: {"price": 51000.0, "change_24h": 0.2},
    )

    quote = data_service.fetch_quote("BTC-USD", "tabdeal")

    assert quote["price"] == 51000.0
    assert quote["is_stale"] is False
    assert quote["price_type"] == "rest_snapshot"


def test_stale_forex_ws_quote_falls_back_to_rest(monkeypatch):
    _disable_quote_cache(monkeypatch)
    monkeypatch.setattr(
        forex_ws,
        "get_forex_price_snapshot",
        lambda ticker: {"price": 50000.0, "observed_at": time.time() - 60},
    )
    monkeypatch.setattr(forex_ws, "get_forex_stats", lambda ticker: {})
    monkeypatch.setattr(
        "core.forex_fetcher.fetch_forex_ticker",
        lambda ticker: {"ticker": ticker, "price": 51000.0, "source": "forex"},
    )

    quote = data_service.fetch_quote("BTC-USD", "forex")

    assert quote["price"] == 51000.0
    assert quote["is_stale"] is False
    assert quote["price_type"] == "rest_snapshot"


def test_stale_or_future_ws_snapshot_is_rejected():
    assert data_service._fresh_ws_quote(
        {"price": 100.0, "observed_at": time.time() - 20},
        max_age_seconds=10,
    ) is None
    assert data_service._fresh_ws_quote(
        {"price": 100.0, "observed_at": time.time() + 20},
        max_age_seconds=10,
    ) is None
