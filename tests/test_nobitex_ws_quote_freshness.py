from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch
import asyncio
import logging
import threading

from services import data_service

import pytest


def _assert_rest_quote_metadata(actual, expected):
    for field in ("ticker", "price", "source"):
        assert actual[field] == expected[field]
    assert actual["is_stale"] is False
    assert actual["price_type"] == "rest_snapshot"
    assert actual["observed_at"]



@pytest.fixture(autouse=True)
def isolate_quote_cache():
    from core import nobitex_ws

    def clear():
        # All caches are process-global; one test must never inherit another
        # test's REST quote, WebSocket price, timestamp, or orderbook.
        data_service.quote_cache.clear()
        nobitex_ws._nobitex_prices.clear()
        nobitex_ws._nobitex_price_observed_at.clear()
        nobitex_ws._nobitex_price_timestamp_sources.clear()
        nobitex_ws._nobitex_book_observed_at.clear()
        nobitex_ws._nobitex_book_received_at.clear()
        nobitex_ws._nobitex_book_timestamp_sources.clear()
        nobitex_ws._nobitex_book_transport_sources.clear()
        nobitex_ws._nobitex_acknowledged_channels.clear()
        nobitex_ws._nobitex_logged_active_channels.clear()
        nobitex_ws._nobitex_rest_refresh_last_attempt = 0.0
        nobitex_ws._nobitex_best_quotes.clear()
        nobitex_ws._nobitex_market_stats.clear()
        nobitex_ws._nobitex_dynamic_symbols.clear()
        nobitex_ws._dynamic_ws_symbol_cursor = 0

    clear()
    yield
    clear()




def test_scheduler_dynamic_feed_omits_static_market_channels():
    from core import nobitex_ws

    assert nobitex_ws._static_nobitex_ws_channels(include_static_channels=False) == []
    assert len(nobitex_ws._static_nobitex_ws_channels()) == 39


def test_scheduler_can_start_and_stop_process_local_websocket_without_running_event_loop(monkeypatch):
    import threading
    import asyncio
    from core import nobitex_ws

    started = threading.Event()

    listener_options = []

    async def fake_listener(*, include_static_channels=True):
        listener_options.append(include_static_channels)
        started.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(nobitex_ws, "_listen_nobitex", fake_listener)
    monkeypatch.setattr(nobitex_ws, "_background_ws_thread", None)
    monkeypatch.setattr(nobitex_ws, "_background_ws_loop", None)
    monkeypatch.setattr(nobitex_ws, "_background_ws_task", None)
    nobitex_ws._background_ws_ready.clear()
    nobitex_ws._background_ws_stop_requested.clear()

    thread = nobitex_ws.start_nobitex_ws_background_thread(include_static_channels=False)
    assert thread is not None
    assert started.wait(timeout=2)
    assert thread.is_alive()
    assert listener_options == [False]
    assert nobitex_ws.start_nobitex_ws_background_thread(include_static_channels=False) is thread

    assert nobitex_ws.stop_nobitex_ws_background_thread(timeout=2) is True
    thread.join(timeout=0.1)
    assert not thread.is_alive()
    assert nobitex_ws._background_ws_thread is None
    assert nobitex_ws._background_ws_loop is None
    assert nobitex_ws._background_ws_task is None


def test_unsubscribed_dynamic_symbol_cache_is_evicted():
    from core import nobitex_ws

    now = datetime.now(timezone.utc)
    nobitex_ws._process_publication(
        "public:trades-AVAXUSDT",
        {"price": "30", "time": int(now.timestamp() * 1000), "type": "buy", "volume": "1"},
    )
    nobitex_ws._process_publication(
        "public:orderbook-AVAXUSDT",
        {
            "lastUpdate": int(now.timestamp() * 1000),
            "bids": [["29.9", "10"]],
            "asks": [["30.1", "10"]],
        },
    )
    assert "AVAX-USD" in nobitex_ws._nobitex_prices
    assert "AVAX-USD" in nobitex_ws._nobitex_best_quotes

    nobitex_ws._clear_nobitex_symbol_cache("AVAXUSDT")

    assert "AVAX-USD" not in nobitex_ws._nobitex_prices
    assert "AVAX-USD" not in nobitex_ws._nobitex_price_observed_at
    assert "AVAX-USD" not in nobitex_ws._nobitex_price_timestamp_sources
    assert "AVAX-USD" not in nobitex_ws._nobitex_book_observed_at
    assert "AVAX-USD" not in nobitex_ws._nobitex_book_received_at
    assert "AVAX-USD" not in nobitex_ws._nobitex_book_timestamp_sources
    assert "AVAX-USD" not in nobitex_ws._nobitex_market_stats
    assert "AVAX-USD" not in nobitex_ws._nobitex_best_quotes


def test_execution_snapshot_requires_fresh_independent_book_and_trade_times():
    from core import nobitex_ws

    now = datetime.now(timezone.utc)
    old_trade = now - timedelta(seconds=6)
    nobitex_ws._process_publication(
        "public:trades-BTCUSDT",
        {"price": "100.4", "time": int(old_trade.timestamp() * 1000), "type": "sell", "volume": "0.1"},
    )
    nobitex_ws._process_publication(
        "public:orderbook-BTCUSDT",
        {
            "lastUpdate": int(now.timestamp() * 1000),
            "bids": [["100", "1"], ["99", "2"]],
            "asks": [["101", "1"], ["102", "2"]],
        },
    )
    snapshot = nobitex_ws.get_nobitex_execution_snapshot("BTC-USD", now=now)
    assert snapshot is not None
    assert snapshot["best_bid"] == 100
    assert snapshot["best_ask"] == 101
    assert snapshot["price"] == 100.4
    assert snapshot["book_age_seconds"] < 0.01
    assert snapshot["trade_is_fresh"] is False
    assert snapshot["trade_stale_reason"] == "trade_too_old"

    stale_book = now - timedelta(seconds=6)
    nobitex_ws._process_publication(
        "public:orderbook-BTCUSDT",
        {
            "lastUpdate": int(stale_book.timestamp() * 1000),
            "bids": [["90", "1"]],
            "asks": [["91", "1"]],
        },
    )
    retained_book = nobitex_ws.get_nobitex_execution_snapshot("BTC-USD", now=now)
    # An out-of-order stale snapshot must not replace the previously fresh book.
    assert retained_book is not None
    assert retained_book["book_age_seconds"] < 0.01


def test_older_trade_publication_cannot_roll_back_newer_trade_cache():
    from core import nobitex_ws

    now = datetime.now(timezone.utc)
    newer = datetime.fromtimestamp(int((now - timedelta(seconds=1)).timestamp() * 1000) / 1000, tz=timezone.utc)
    older = datetime.fromtimestamp(int((now - timedelta(seconds=10)).timestamp() * 1000) / 1000, tz=timezone.utc)
    nobitex_ws._process_publication(
        "public:trades-BTCUSDT",
        {"price": "101", "time": int(newer.timestamp() * 1000), "type": "buy", "volume": "0.1"},
    )
    nobitex_ws._process_publication(
        "public:trades-BTCUSDT",
        {"price": "99", "time": int(older.timestamp() * 1000), "type": "sell", "volume": "0.1"},
    )

    snapshot = nobitex_ws.get_nobitex_price_snapshot("BTC-USD")
    assert snapshot["price"] == 101
    observed_at = datetime.fromisoformat(snapshot["price_observed_at"])
    # Nobitex trade timestamps are millisecond-resolution Unix timestamps.
    assert int(observed_at.timestamp() * 1000) == int(newer.timestamp() * 1000)


def test_older_orderbook_publication_cannot_roll_back_newer_executable_book():
    from core import nobitex_ws

    now = datetime.now(timezone.utc)
    newer = datetime.fromtimestamp(int((now - timedelta(seconds=1)).timestamp() * 1000) / 1000, tz=timezone.utc)
    older = datetime.fromtimestamp(int((now - timedelta(seconds=10)).timestamp() * 1000) / 1000, tz=timezone.utc)
    nobitex_ws._process_publication(
        "public:orderbook-BTCUSDT",
        {
            "lastUpdate": int(newer.timestamp() * 1000),
            "bids": [["100", "1"]],
            "asks": [["101", "1"]],
        },
    )
    nobitex_ws._process_publication(
        "public:orderbook-BTCUSDT",
        {
            "lastUpdate": int(older.timestamp() * 1000),
            "bids": [["90", "1"]],
            "asks": [["91", "1"]],
        },
    )

    snapshot = nobitex_ws.get_nobitex_price_snapshot("BTC-USD")
    assert snapshot["best_bid"] == 100
    assert snapshot["best_ask"] == 101
    observed_at = datetime.fromisoformat(snapshot["book_observed_at"])
    # Nobitex order-book timestamps are millisecond-resolution Unix timestamps.
    assert int(observed_at.timestamp() * 1000) == int(newer.timestamp() * 1000)


def test_execution_snapshot_rejects_book_without_exchange_timestamp():
    from core import nobitex_ws

    now = datetime.now(timezone.utc)
    nobitex_ws._process_publication(
        "public:orderbook-BTCUSDT",
        {
            "bids": [["100", "1"]],
            "asks": [["101", "1"]],
        },
    )

    snapshot = nobitex_ws.get_nobitex_execution_snapshot("BTC-USD", now=now)
    assert snapshot is None


def test_nobitex_quote_uses_fresh_websocket_last_trade():
    now = datetime.now(timezone.utc)
    snapshot = {"price": 100.5, "observed_at": now.isoformat(), "timestamp_source": "exchange_trade_time", "price_timestamp_source": "exchange_trade_time"}
    with patch("core.nobitex_ws.get_nobitex_price_snapshot", return_value=snapshot), patch(
        "core.nobitex_ws.get_nobitex_stats", return_value={"dayChange": "1.2"}
    ), patch("services.data_service.fetch_quote_by_source") as rest:
        quote = data_service.fetch_quote("BTC-USD", "nobitex")

    assert quote["price"] == 100.5
    assert quote["price_type"] == "last_trade"
    assert quote["observed_at"] == now.isoformat()
    assert quote["age_seconds"] <= 5
    rest.assert_not_called()


def test_nobitex_quote_rejects_stale_websocket_and_uses_rest():
    stale = datetime.now(timezone.utc) - timedelta(seconds=6)
    snapshot = {"price": 100.5, "observed_at": stale.isoformat(), "timestamp_source": "exchange_trade_time", "price_timestamp_source": "exchange_trade_time"}
    rest_quote = {"ticker": "BTC-USD", "price": 101.0, "source": "nobitex"}
    with patch("core.nobitex_ws.get_nobitex_price_snapshot", return_value=snapshot), patch(
        "core.nobitex_ws.get_nobitex_stats", return_value={}
    ), patch("services.data_service.fetch_quote_by_source", return_value=rest_quote) as rest:
        quote = data_service.fetch_quote("BTC-USD", "nobitex")

    _assert_rest_quote_metadata(quote, rest_quote)
    rest.assert_called_once_with("BTC-USD", "nobitex")


def test_nobitex_quote_rejects_future_websocket_timestamp_and_uses_rest():
    future = datetime.now(timezone.utc) + timedelta(seconds=2)
    snapshot = {"price": 100.5, "observed_at": future.isoformat(), "timestamp_source": "exchange_trade_time", "price_timestamp_source": "exchange_trade_time"}
    rest_quote = {"ticker": "BTC-USD", "price": 101.0, "source": "nobitex"}
    with patch("core.nobitex_ws.get_nobitex_price_snapshot", return_value=snapshot), patch(
        "core.nobitex_ws.get_nobitex_stats", return_value={}
    ), patch("services.data_service.fetch_quote_by_source", return_value=rest_quote) as rest:
        quote = data_service.fetch_quote("BTC-USD", "nobitex")

    _assert_rest_quote_metadata(quote, rest_quote)
    rest.assert_called_once_with("BTC-USD", "nobitex")


def test_nobitex_ws_snapshot_contains_normalized_best_bid_and_ask():
    from core import nobitex_ws

    ticker = "BTC-USD"
    nobitex_ws._nobitex_prices.pop(ticker, None)
    nobitex_ws._nobitex_price_observed_at.pop(ticker, None)
    nobitex_ws._nobitex_price_timestamp_sources.pop(ticker, None)
    nobitex_ws._nobitex_best_quotes.pop(ticker, None)

    nobitex_ws._process_publication(
        "public:orderbook-BTCUSDT",
        {
            "lastTradePrice": "100.5",
            "bids": [["100", "1"], ["99", "1"]],
            "asks": [["101", "1"], ["102", "1"]],
        },
    )
    snapshot = nobitex_ws.get_nobitex_price_snapshot(ticker)

    assert snapshot is not None
    # Orderbook lastTradePrice is not a trade event and must not refresh trade age.
    assert snapshot["price"] is None
    assert snapshot["best_bid"] == 100.0
    assert snapshot["best_ask"] == 101.0
    assert snapshot["mid"] == 100.5
    assert snapshot["bids"] == [
        {"price": 100.0, "quantity": 1.0},
        {"price": 99.0, "quantity": 1.0},
    ]
    assert snapshot["asks"] == [
        {"price": 101.0, "quantity": 1.0},
        {"price": 102.0, "quantity": 1.0},
    ]


def test_nobitex_ws_irt_best_quotes_are_converted_from_rial_to_toman():
    from core import nobitex_ws

    ticker = "BTC-IRT"
    nobitex_ws._nobitex_prices.pop(ticker, None)
    nobitex_ws._nobitex_price_observed_at.pop(ticker, None)
    nobitex_ws._nobitex_price_timestamp_sources.pop(ticker, None)
    nobitex_ws._nobitex_best_quotes.pop(ticker, None)

    nobitex_ws._process_publication(
        "public:orderbook-BTCIRT",
        {
            "lastTradePrice": "100500",
            "bids": [["100000", "1"]],
            "asks": [["101000", "1"]],
        },
    )
    snapshot = nobitex_ws.get_nobitex_price_snapshot(ticker)

    assert snapshot is not None
    assert snapshot["price"] is None
    assert snapshot["best_bid"] == 10000.0
    assert snapshot["best_ask"] == 10100.0


def test_nobitex_ws_trade_channel_uses_actual_exchange_trade_timestamp():
    from core import nobitex_ws

    ticker = "BTC-USD"
    trade_time = datetime.now(timezone.utc) - timedelta(seconds=2)
    nobitex_ws._process_publication(
        "public:trades-BTCUSDT",
        {"price": "100.5", "time": int(trade_time.timestamp() * 1000), "type": "buy", "volume": "0.1"},
    )
    snapshot = nobitex_ws.get_nobitex_price_snapshot(ticker)

    assert snapshot is not None
    assert snapshot["price"] == 100.5
    assert snapshot["price_timestamp_source"] == "exchange_trade_time"
    observed = datetime.fromisoformat(snapshot["price_observed_at"])
    assert abs((observed - trade_time).total_seconds()) < 0.01


def test_nobitex_ws_irt_trade_price_is_converted_to_toman():
    from core import nobitex_ws

    nobitex_ws._process_publication(
        "public:trades-BTCIRT",
        {"price": "100500", "time": int(datetime.now(timezone.utc).timestamp() * 1000), "type": "buy", "volume": "0.1"},
    )
    snapshot = nobitex_ws.get_nobitex_price_snapshot("BTC-IRT")
    assert snapshot is not None
    assert snapshot["price"] == 10050.0
    assert snapshot["price_timestamp_source"] == "exchange_trade_time"


def test_nobitex_ws_uses_exchange_last_update_not_receipt_time():
    from datetime import datetime, timedelta, timezone
    from core import nobitex_ws

    ticker = "BTC-USD"
    nobitex_ws._nobitex_prices.pop(ticker, None)
    nobitex_ws._nobitex_price_observed_at.pop(ticker, None)
    nobitex_ws._nobitex_price_timestamp_sources.pop(ticker, None)
    nobitex_ws._nobitex_best_quotes.pop(ticker, None)

    exchange_time = datetime.now(timezone.utc) - timedelta(seconds=20)
    last_update_ms = int(exchange_time.timestamp() * 1000)
    nobitex_ws._process_publication(
        "public:orderbook-BTCUSDT",
        {
            "lastTradePrice": "100.5",
            "lastUpdate": str(last_update_ms),
            "bids": [["100", "1"]],
            "asks": [["101", "1"]],
        },
    )
    snapshot = nobitex_ws.get_nobitex_price_snapshot(ticker)

    assert snapshot is not None
    assert snapshot["price"] is None
    observed_at = datetime.fromisoformat(snapshot["book_observed_at"])
    assert abs((observed_at - exchange_time).total_seconds()) < 0.01
    assert snapshot["book_timestamp_source"] == "exchange_last_update"


def test_nobitex_quote_rejects_receipt_time_without_exchange_timestamp():
    now = datetime.now(timezone.utc)
    snapshot = {"price": 100.5, "observed_at": now.isoformat(), "timestamp_source": "received_at"}
    rest_quote = {"ticker": "BTC-USD", "price": 101.0, "source": "nobitex"}
    with patch("core.nobitex_ws.get_nobitex_price_snapshot", return_value=snapshot), patch(
        "core.nobitex_ws.get_nobitex_stats", return_value={}
    ), patch("services.data_service.fetch_quote_by_source", return_value=rest_quote) as rest:
        quote = data_service.fetch_quote("BTC-USD", "nobitex")

    _assert_rest_quote_metadata(quote, rest_quote)
    rest.assert_called_once_with("BTC-USD", "nobitex")


def test_nobitex_ws_keeps_last_trade_but_rejects_crossed_orderbook():
    from core import nobitex_ws

    nobitex_ws._process_publication(
        "public:trades-BTCUSDT",
        {"price": "100.5", "time": int(datetime.now(timezone.utc).timestamp() * 1000), "type": "buy", "volume": "0.1"},
    )
    nobitex_ws._process_publication(
        "public:orderbook-BTCUSDT",
        {
            "lastTradePrice": "100.5",
            "bids": [["101", "1"], ["100.5", "1"]],
            "asks": [["100.8", "1"], ["100.7", "1"]],
        },
    )
    snapshot = nobitex_ws.get_nobitex_price_snapshot("BTC-USD")

    assert snapshot is not None
    assert snapshot["price"] == 100.5
    assert snapshot["price_timestamp_source"] == "exchange_trade_time"
    assert snapshot["best_bid"] is None
    assert snapshot["best_ask"] is None


def test_nobitex_ws_accepts_book_update_without_last_trade_price():
    from core import nobitex_ws

    nobitex_ws._process_publication(
        "public:orderbook-BTCUSDT",
        {
            "lastUpdate": str(int(datetime.now(timezone.utc).timestamp() * 1000)),
            "bids": [["99", "1"]],
            "asks": [["101", "1"]],
        },
    )
    snapshot = nobitex_ws.get_nobitex_price_snapshot("BTC-USD")

    assert snapshot is not None
    assert snapshot["price"] is None
    assert snapshot["best_bid"] == 99.0
    assert snapshot["best_ask"] == 101.0
    assert snapshot["timestamp_source"] == "exchange_last_update"


def test_new_book_publication_does_not_refresh_an_older_last_trade():
    from datetime import datetime, timedelta, timezone
    from core import nobitex_ws

    ticker = "BTC-USD"
    old_trade_time = datetime.now(timezone.utc) - timedelta(seconds=20)
    new_book_time = datetime.now(timezone.utc)
    channel = "public:orderbook-BTCUSDT"

    nobitex_ws._process_publication(
        "public:trades-BTCUSDT",
        {"price": "100.5", "time": int(old_trade_time.timestamp() * 1000), "type": "buy", "volume": "0.1"},
    )
    nobitex_ws._process_publication(
        channel,
        {
            "lastUpdate": int(new_book_time.timestamp() * 1000),
            "bids": [["100.2", "1"]],
            "asks": [["100.8", "1"]],
        },
    )

    snapshot = nobitex_ws.get_nobitex_price_snapshot(ticker)
    assert snapshot is not None
    assert snapshot["price"] == 100.5
    assert snapshot["price_timestamp_source"] == "exchange_trade_time"
    price_time = datetime.fromisoformat(snapshot["price_observed_at"])
    book_time = datetime.fromisoformat(snapshot["book_observed_at"])
    assert price_time < book_time
    assert snapshot["best_bid"] == 100.2
    assert snapshot["best_ask"] == 100.8

    rest_quote = {"ticker": ticker, "price": 101.0, "source": "nobitex"}
    with patch("services.data_service.fetch_quote_by_source", return_value=rest_quote) as rest:
        quote = data_service.fetch_quote(ticker, "nobitex")
    _assert_rest_quote_metadata(quote, rest_quote)
    rest.assert_called_once_with(ticker, "nobitex")


def test_fresh_orderbook_does_not_make_old_last_trade_look_fresh():
    now = datetime.now(timezone.utc)
    stale_price_time = now - timedelta(seconds=10)
    snapshot = {
        "price": 100.5,
        "observed_at": now.isoformat(),
        "timestamp_source": "exchange_last_update",
        "price_observed_at": stale_price_time.isoformat(),
        "price_timestamp_source": "exchange_trade_time",
        "book_observed_at": now.isoformat(),
        "book_timestamp_source": "exchange_last_update",
        "best_bid": 100.4,
        "best_ask": 100.6,
    }
    rest_quote = {"ticker": "BTC-USD", "price": 101.0, "source": "nobitex"}
    with patch("core.nobitex_ws.get_nobitex_price_snapshot", return_value=snapshot), patch(
        "core.nobitex_ws.get_nobitex_stats", return_value={}
    ), patch("services.data_service.fetch_quote_by_source", return_value=rest_quote) as rest:
        quote = data_service.fetch_quote("BTC-USD", "nobitex")

    _assert_rest_quote_metadata(quote, rest_quote)
    rest.assert_called_once_with("BTC-USD", "nobitex")


def test_ws_listener_backs_off_after_disconnect_instead_of_reconnecting_immediately(monkeypatch):
    import asyncio
    from core import nobitex_ws

    clients = []

    class FakeSubscription:
        async def subscribe(self):
            return None

    class FakeClient:
        def __init__(self, **kwargs):
            self.state = "connected"
            self.connected = True
            clients.append(self)

        def new_subscription(self, channel, handler):
            return FakeSubscription()

        async def connect(self):
            return None

    sleep_calls = []

    async def controlled_sleep(seconds):
        sleep_calls.append(seconds)
        if len(sleep_calls) == 1:
            clients[0].state = "disconnected"
            clients[0].connected = False
            return
        if len(sleep_calls) == 2:
            assert seconds == 5
            raise asyncio.CancelledError
        raise AssertionError("unexpected immediate reconnect")

    monkeypatch.setattr(nobitex_ws, "refresh_nobitex_orderbooks_rest", lambda: {"status": "no_active_symbols", "requested": 0, "updated": 0})
    monkeypatch.setattr(nobitex_ws, "Client", FakeClient)
    monkeypatch.setattr(nobitex_ws, "_NobitexClientEventHandler", lambda: None)
    monkeypatch.setattr(nobitex_ws.asyncio, "sleep", controlled_sleep)

    asyncio.run(nobitex_ws._listen_nobitex())

    assert len(clients) == 1
    assert sleep_calls == [2, 5]


def test_ws_listener_keeps_sdk_managed_reconnect_when_state_is_connecting(monkeypatch):
    import asyncio
    from core import nobitex_ws

    nobitex_ws.set_nobitex_ws_symbols(["AVAX-USD"])
    clients = []

    class FakeSubscription:
        def __init__(self, channel):
            self.channel = channel

        async def subscribe(self):
            clients[-1].subscribed.append(self.channel)

    class FakeClient:
        def __init__(self, **kwargs):
            self.state = "connecting"
            self.connected = False
            self.subscribed = []
            clients.append(self)

        def new_subscription(self, channel, handler):
            return FakeSubscription(channel)

        async def connect(self):
            return None

    sleep_calls = []

    async def controlled_sleep(seconds):
        sleep_calls.append(seconds)
        if len(sleep_calls) == 2:
            raise asyncio.CancelledError

    monkeypatch.setattr(nobitex_ws, "Client", FakeClient)
    monkeypatch.setattr(nobitex_ws, "_NobitexClientEventHandler", lambda: None)
    monkeypatch.setattr(nobitex_ws.asyncio, "sleep", controlled_sleep)

    try:
        asyncio.run(nobitex_ws._listen_nobitex())
    finally:
        nobitex_ws.set_nobitex_ws_symbols([])

    assert len(clients) == 1
    assert sleep_calls == [2, 2]
    assert "public:orderbook-AVAXUSDT" not in clients[0].subscribed
    assert "public:trades-AVAXUSDT" not in clients[0].subscribed


def test_dynamic_ws_symbol_mapping_and_channel_set_is_bounded():
    from core import nobitex_ws

    assert nobitex_ws._nobitex_exchange_symbol("BTC-USD") == "BTCUSDT"
    assert nobitex_ws._nobitex_exchange_symbol("SOLUSD") == "SOLUSDT"
    assert nobitex_ws._nobitex_exchange_symbol("ETH-IRT") == "ETHIRT"
    assert nobitex_ws._nobitex_exchange_symbol("BTCUSDT") == "BTCUSDT"
    assert nobitex_ws._nobitex_exchange_symbol("invalid") is None

    assert nobitex_ws.set_nobitex_ws_symbols(["BTC-USD", "ETH-IRT", "BTCUSDT"]) == 2
    assert nobitex_ws._dynamic_nobitex_ws_channels() == {
        "public:orderbook-BTCUSDT",
        "public:trades-BTCUSDT",
        "public:orderbook-ETHIRT",
        "public:trades-ETHIRT",
    }

    assert nobitex_ws.set_nobitex_ws_symbols(
        [f"COIN{i}USDT" for i in range(250)]
    ) == nobitex_ws._MAX_DYNAMIC_WS_SYMBOLS
    assert len(nobitex_ws._dynamic_nobitex_ws_channels()) == 400
    nobitex_ws.set_nobitex_ws_symbols([])



def test_ws_listener_subscribes_to_new_active_paper_symbols(monkeypatch):
    import asyncio
    from core import nobitex_ws

    nobitex_ws.set_nobitex_ws_symbols(["AVAX-USD"])
    clients = []

    class FakeSubscription:
        def __init__(self, channel):
            self.channel = channel

        async def subscribe(self):
            clients[-1].subscribed.append(self.channel)

        async def unsubscribe(self):
            clients[-1].unsubscribed.append(self.channel)

    class FakeClient:
        def __init__(self, **kwargs):
            self.connected = True
            self.subscribed = []
            self.unsubscribed = []
            self.removed = []
            clients.append(self)

        def new_subscription(self, channel, handler):
            return FakeSubscription(channel)

        def remove_subscription(self, sub):
            clients[-1].removed.append(sub.channel)

        async def connect(self):
            return None

    sleep_calls = 0

    async def controlled_sleep(_seconds):
        nonlocal sleep_calls
        sleep_calls += 1
        if sleep_calls == 1:
            return
        if sleep_calls == 2:
            nobitex_ws.set_nobitex_ws_symbols([])
            return
        raise asyncio.CancelledError

    monkeypatch.setattr(nobitex_ws, "Client", FakeClient)
    monkeypatch.setattr(nobitex_ws, "_NobitexClientEventHandler", lambda: None)
    monkeypatch.setattr(nobitex_ws.asyncio, "sleep", controlled_sleep)

    try:
        asyncio.run(nobitex_ws._listen_nobitex())
    finally:
        nobitex_ws.set_nobitex_ws_symbols([])

    assert "public:orderbook-AVAXUSDT" in clients[0].subscribed
    assert "public:trades-AVAXUSDT" in clients[0].subscribed
    assert set(clients[0].unsubscribed) == {
        "public:orderbook-AVAXUSDT", "public:trades-AVAXUSDT"
    }
    assert set(clients[0].removed) == set(clients[0].unsubscribed)
    assert len(clients[0].subscribed) == len(set(clients[0].subscribed))




def test_dynamic_trade_subscription_reports_success_publication_and_errors(caplog, monkeypatch):
    from core import nobitex_ws
    from core.nobitex_ws import _StatsHandler

    channel = "public:trades-BNBUSDT"
    handler = _StatsHandler(channel, dynamic=True)

    with caplog.at_level(logging.INFO):
        asyncio.run(handler.on_subscribed(SimpleNamespace(channel=channel)))
    assert "active trade channel subscribed: public:trades-BNBUSDT" in caplog.text

    def mark_trade_processed(channel_name, data):
        ticker = nobitex_ws._nobitex_to_standard("BNBUSDT")
        nobitex_ws._nobitex_price_observed_at[ticker] = datetime.now(timezone.utc)

    monkeypatch.setattr(nobitex_ws, "_process_publication", mark_trade_processed)
    publication = SimpleNamespace(pub=SimpleNamespace(data={"price": "600", "time": "1790000000000"}))
    with caplog.at_level(logging.INFO):
        asyncio.run(handler.on_publication(publication))
    assert "first trade publication processed: public:trades-BNBUSDT" in caplog.text

    with caplog.at_level(logging.WARNING):
        asyncio.run(handler.on_error(
            SimpleNamespace(code=103, error=RuntimeError("subscription rejected"))
        ))
    assert "trade channel subscription error: public:trades-BNBUSDT code=103 error=RuntimeError" in caplog.text


def test_static_trade_subscription_logs_when_symbol_becomes_active(caplog):
    from core import nobitex_ws
    from core.nobitex_ws import _StatsHandler

    channel = "public:trades-BTCUSDT"
    nobitex_ws.set_nobitex_ws_symbols(["BTC-USD"])
    handler = _StatsHandler(channel)
    try:
        with caplog.at_level(logging.INFO):
            asyncio.run(handler.on_subscribed(SimpleNamespace(channel=channel)))
            asyncio.run(handler.on_subscribing(SimpleNamespace(code=1, reason="reconnect")))
    finally:
        nobitex_ws.set_nobitex_ws_symbols([])

    assert "active trade channel subscribed: public:trades-BTCUSDT" in caplog.text
    assert "active trade channel subscribing/reconnecting: public:trades-BTCUSDT" in caplog.text


def test_dynamic_trade_subscription_reports_invalid_first_publication_once(caplog, monkeypatch):
    from core import nobitex_ws
    from core.nobitex_ws import _StatsHandler

    channel = "public:trades-BNBUSDT"
    handler = _StatsHandler(channel, dynamic=True)
    monkeypatch.setattr(nobitex_ws, "_process_publication", lambda *_args: None)
    publication = SimpleNamespace(pub=SimpleNamespace(data={"unexpected": "shape"}))

    with caplog.at_level(logging.WARNING):
        asyncio.run(handler.on_publication(publication))
        asyncio.run(handler.on_publication(publication))

    assert caplog.text.count("first trade publication did not update quote cache") == 1



def test_static_trade_channel_reports_first_publication_when_symbol_is_active(caplog, monkeypatch):
    from core import nobitex_ws
    from core.nobitex_ws import _StatsHandler

    channel = "public:trades-ETHUSDT"
    handler = _StatsHandler(channel)
    monkeypatch.setattr(nobitex_ws, "_nobitex_dynamic_symbols", {"ETHUSDT"})

    def mark_trade_processed(channel_name, data):
        ticker = nobitex_ws._nobitex_to_standard("ETHUSDT")
        nobitex_ws._nobitex_price_observed_at[ticker] = datetime.now(timezone.utc)

    monkeypatch.setattr(nobitex_ws, "_process_publication", mark_trade_processed)
    publication = SimpleNamespace(pub=SimpleNamespace(data={"price": "3000", "time": "1790000000000"}))
    with caplog.at_level(logging.INFO):
        asyncio.run(handler.on_publication(publication))
    assert "first trade publication processed: public:trades-ETHUSDT" in caplog.text
def test_stale_invalid_orderbook_does_not_wipe_valid_exchange_book():
    from core import nobitex_ws
    now = datetime.now(timezone.utc)
    newer_ms = int((now - timedelta(seconds=1)).timestamp() * 1000)
    older_ms = int((now - timedelta(seconds=10)).timestamp() * 1000)
    nobitex_ws._process_publication("public:orderbook-BTCUSDT", {"lastUpdate": newer_ms, "bids": [["100", "1"]], "asks": [["101", "1"]]})
    nobitex_ws._process_publication("public:orderbook-BTCUSDT", {"lastUpdate": older_ms, "bids": [["105", "1"]], "asks": [["104", "1"]]})
    snap = nobitex_ws.get_nobitex_price_snapshot("BTC-USD")
    assert snap is not None and snap["best_bid"] == 100.0 and snap["best_ask"] == 101.0
    assert nobitex_ws._nobitex_book_timestamp_sources["BTC-USD"] == "exchange_last_update"
    assert int(datetime.fromisoformat(snap["book_observed_at"]).timestamp() * 1000) == newer_ms
    nobitex_ws._process_publication("public:orderbook-BTCUSDT", {"bids": [["106", "1"]], "asks": [["103", "1"]]})
    retained = nobitex_ws.get_nobitex_price_snapshot("BTC-USD")
    assert retained is not None and retained["best_bid"] == 100.0 and retained["best_ask"] == 101.0
    assert nobitex_ws._nobitex_book_timestamp_sources["BTC-USD"] == "exchange_last_update"
    assert int(datetime.fromisoformat(retained["book_observed_at"]).timestamp() * 1000) == newer_ms
def test_orderbook_clock_skew_domain_separation():
    from core import nobitex_ws
    now = datetime.now(timezone.utc)
    now_ms = int(now.timestamp() * 1000)
    nobitex_ws._nobitex_book_observed_at["BTC-USD"] = now + timedelta(hours=1)
    nobitex_ws._nobitex_book_timestamp_sources["BTC-USD"] = "received_at"
    nobitex_ws._nobitex_best_quotes["BTC-USD"] = {"best_bid": 80.0, "best_ask": 81.0, "mid": 80.5, "spread_pct": 1.24, "bids": [], "asks": []}
    nobitex_ws._process_publication("public:orderbook-BTCUSDT", {"lastUpdate": now_ms, "bids": [["100", "1"]], "asks": [["101", "1"]]})
    snap = nobitex_ws.get_nobitex_price_snapshot("BTC-USD")
    assert snap is not None and snap["best_bid"] == 100.0 and snap["best_ask"] == 101.0
    assert nobitex_ws._nobitex_book_timestamp_sources["BTC-USD"] == "exchange_last_update"
    assert int(datetime.fromisoformat(snap["book_observed_at"]).timestamp() * 1000) == now_ms
    nobitex_ws._process_publication("public:orderbook-BTCUSDT", {"bids": [["90", "1"]], "asks": [["91", "1"]]})
    retained = nobitex_ws.get_nobitex_price_snapshot("BTC-USD")
    assert retained is not None and retained["best_bid"] == 100.0 and retained["best_ask"] == 101.0
    assert nobitex_ws._nobitex_book_timestamp_sources["BTC-USD"] == "exchange_last_update"
    assert int(datetime.fromisoformat(retained["book_observed_at"]).timestamp() * 1000) == now_ms
def test_concurrent_orderbook_writes_and_snapshot_reads_are_atomic():
    import threading
    from core import nobitex_ws
    base_ms = int((datetime.now(timezone.utc) - timedelta(seconds=2)).timestamp() * 1000)
    errors = []
    reads = [0]
    done = threading.Event()
    def writer():
        try:
            for i in range(1, 201):
                bid = 1000 + i
                nobitex_ws._process_publication("public:orderbook-BTCUSDT", {"lastUpdate": base_ms + i, "bids": [[str(bid), "1"]], "asks": [[str(bid + 1), "1"]]})
        finally:
            done.set()
    def reader():
        while not done.is_set() or reads[0] < 10:
            snap = nobitex_ws.get_nobitex_price_snapshot("BTC-USD")
            if snap is not None:
                reads[0] += 1
                bid, ask = snap["best_bid"], snap["best_ask"]
                observed_ms = int(datetime.fromisoformat(snap["book_observed_at"]).timestamp() * 1000)
                expected_ms = base_ms + int(bid - 1000)
                if ask != bid + 1.0 or observed_ms != expected_ms:
                    errors.append((bid, ask, observed_ms, expected_ms))
    t_writer = threading.Thread(target=writer)
    t_reader = threading.Thread(target=reader)
    t_writer.start()
    t_reader.start()
    t_writer.join(timeout=5)
    t_reader.join(timeout=5)
    assert not t_writer.is_alive() and not t_reader.is_alive()
    assert not errors and reads[0] > 0

def test_dynamic_ws_symbol_universe_rotates_fairly_across_bounded_pages():
    from core import nobitex_ws

    symbols = [f"COIN{i:03d}USDT" for i in range(450)]

    assert nobitex_ws.set_nobitex_ws_symbols(symbols) == 200
    first = set(nobitex_ws._nobitex_dynamic_symbols)
    assert first == set(symbols[:200])

    assert nobitex_ws.set_nobitex_ws_symbols(symbols) == 200
    second = set(nobitex_ws._nobitex_dynamic_symbols)
    assert second == set(symbols[200:400])
    assert first.isdisjoint(second)

    assert nobitex_ws.set_nobitex_ws_symbols(symbols) == 50
    third = set(nobitex_ws._nobitex_dynamic_symbols)
    assert third == set(symbols[400:])
    assert second.isdisjoint(third)

    # Every active symbol is covered before the cursor wraps.
    assert first | second | third == set(symbols)

    assert nobitex_ws.set_nobitex_ws_symbols(symbols) == 200
    assert set(nobitex_ws._nobitex_dynamic_symbols) == first


def test_dynamic_ws_symbol_rotation_resets_when_universe_fits_capacity():
    from core import nobitex_ws

    oversized = [f"COIN{i:03d}USDT" for i in range(450)]
    nobitex_ws.set_nobitex_ws_symbols(oversized)
    nobitex_ws.set_nobitex_ws_symbols(oversized)

    small = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]
    assert nobitex_ws.set_nobitex_ws_symbols(small) == len(small)
    assert nobitex_ws._nobitex_dynamic_symbols == set(small)
    assert nobitex_ws._dynamic_ws_symbol_cursor == 0



def test_dynamic_paper_symbols_are_resubscribed_after_terminal_ws_reconnect(monkeypatch):
    import asyncio
    from core import nobitex_ws

    nobitex_ws.set_nobitex_ws_symbols(["AVAXUSDT"])
    clients = []

    class FakeSubscription:
        def __init__(self, owner, channel):
            self.owner = owner
            self.channel = channel

        async def subscribe(self):
            self.owner.subscribed.append(self.channel)

        async def unsubscribe(self):
            self.owner.unsubscribed.append(self.channel)

    class FakeClient:
        def __init__(self, **kwargs):
            self.state = "connected"
            self.subscribed = []
            self.unsubscribed = []
            self.disconnected = False
            clients.append(self)

        def new_subscription(self, channel, handler):
            return FakeSubscription(self, channel)

        async def connect(self):
            return None

        async def disconnect(self):
            self.disconnected = True

        def remove_subscription(self, sub):
            return None

    sleep_calls = 0

    async def controlled_sleep(_seconds):
        nonlocal sleep_calls
        sleep_calls += 1
        if sleep_calls == 2:
            clients[0].state = "disconnected"
            return
        if sleep_calls == 6:
            raise asyncio.CancelledError
        return

    monkeypatch.setattr(nobitex_ws, "Client", FakeClient)
    monkeypatch.setattr(nobitex_ws, "_NobitexClientEventHandler", lambda: None)
    monkeypatch.setattr(nobitex_ws.asyncio, "sleep", controlled_sleep)

    try:
        asyncio.run(nobitex_ws._listen_nobitex())
    finally:
        nobitex_ws.set_nobitex_ws_symbols([])

    assert len(clients) == 2
    assert clients[0].disconnected is True
    expected = {
        "public:orderbook-AVAXUSDT",
        "public:trades-AVAXUSDT",
    }
    assert expected.issubset(set(clients[0].subscribed))
    assert expected.issubset(set(clients[1].subscribed))
    assert clients[1].disconnected is True


def test_rest_bulk_orderbook_bootstraps_active_symbol(monkeypatch):
    from core import nobitex_ws
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    response = SimpleNamespace(
        raise_for_status=lambda: None,
        json=lambda: {"status": "ok", "BTCUSDT": {
            "lastUpdate": now_ms, "bids": [["100", "2"], ["99", "3"]],
            "asks": [["101", "2"], ["102", "3"]],
        }},
    )
    with patch("core.nobitex_ws.requests.get", return_value=response) as get:
        result = nobitex_ws.refresh_nobitex_orderbooks_rest(["BTCUSDT"], force=True)
    get.assert_called_once_with(nobitex_ws.NOBITEX_REST_ORDERBOOK_ALL_URL, timeout=nobitex_ws.NOBITEX_REST_ORDERBOOK_TIMEOUT, headers={"Accept": "application/json", "Accept-Encoding": "gzip, deflate"})
    assert result == {"status": "ok", "requested": 1, "updated": 1}
    snap = nobitex_ws.get_nobitex_execution_snapshot("BTC-USD")
    assert snap is not None and snap["book_transport_source"] == "rest_snapshot"




def test_rest_refresh_does_not_count_receipt_only_as_orderbook_update(monkeypatch):
    from core import nobitex_ws

    old_update_ms = int((datetime.now(timezone.utc) - timedelta(seconds=10)).timestamp() * 1000)
    response = SimpleNamespace(
        raise_for_status=lambda: None,
        json=lambda: {"status": "ok", "BTCUSDT": {
            "lastUpdate": old_update_ms,
            "bids": [["100", "2"], ["99", "3"]],
            "asks": [["101", "2"], ["102", "3"]],
        }},
    )
    monkeypatch.setattr("core.nobitex_ws.requests.get", lambda *args, **kwargs: response)

    first = nobitex_ws.refresh_nobitex_orderbooks_rest(["BTCUSDT"], force=True)
    first_received_at = nobitex_ws.get_nobitex_price_snapshot("BTC-USD")["book_received_at"]
    second = nobitex_ws.refresh_nobitex_orderbooks_rest(["BTCUSDT"], force=True)
    second_received_at = nobitex_ws.get_nobitex_price_snapshot("BTC-USD")["book_received_at"]

    assert first == {"status": "ok", "requested": 1, "updated": 1}
    assert second == {"status": "books_fresh", "requested": 1, "updated": 0}
    assert second_received_at >= first_received_at

def test_websocket_book_wins_over_equal_timestamp_rest_snapshot():
    from core import nobitex_ws
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    nobitex_ws._process_publication("public:orderbook-BTCUSDT", {"lastUpdate": now_ms, "bids": [["100", "1"]], "asks": [["101", "1"]]})
    nobitex_ws._process_publication("public:orderbook-BTCUSDT", {"lastUpdate": now_ms, "bids": [["90", "1"]], "asks": [["91", "1"]]}, transport_source="rest_snapshot")
    snap = nobitex_ws.get_nobitex_price_snapshot("BTC-USD")
    assert snap["best_bid"] == 100 and snap["book_transport_source"] == "websocket"


def test_malformed_orderbook_does_not_erase_last_known_good_book():
    from core import nobitex_ws
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    nobitex_ws._process_publication("public:orderbook-BTCUSDT", {"lastUpdate": now_ms, "bids": [["100", "1"]], "asks": [["101", "1"]]})
    nobitex_ws._process_publication("public:orderbook-BTCUSDT", {"lastUpdate": now_ms + 1, "bids": [["102", "1"]], "asks": [["101", "1"]]})
    snap = nobitex_ws.get_nobitex_price_snapshot("BTC-USD")
    assert snap["best_bid"] == 100 and snap["best_ask"] == 101


def test_orderbook_diagnostic_reports_missing_and_stale_books():
    from core import nobitex_ws
    now = datetime.now(timezone.utc)
    assert nobitex_ws.get_nobitex_execution_snapshot_diagnostic("BTC-USD", now=now)["reason"] == "book_missing"
    old = now - timedelta(seconds=8)
    nobitex_ws._process_publication("public:orderbook-BTCUSDT", {"lastUpdate": int(old.timestamp() * 1000), "bids": [["100", "1"]], "asks": [["101", "1"]]})
    result = nobitex_ws.get_nobitex_execution_snapshot_diagnostic("BTC-USD", now=now)
    assert result["reason"] == "book_stale" and result["book_age_seconds"] >= 7


def test_orderbook_and_trade_subscription_acknowledgements_are_tracked():
    import asyncio
    from core import nobitex_ws
    nobitex_ws.set_nobitex_ws_symbols(["BTCUSDT"])
    async def ack():
        await nobitex_ws._StatsHandler("public:orderbook-BTCUSDT").on_subscribed(SimpleNamespace())
        await nobitex_ws._StatsHandler("public:trades-BTCUSDT").on_subscribed(SimpleNamespace())
    asyncio.run(ack())
    assert nobitex_ws.get_nobitex_ws_subscription_status(["BTC-USD"]) == {"active_symbols": 1, "orderbook_acknowledged": 1, "trade_acknowledged": 1}

def test_rest_refresh_replaces_recent_receive_only_book_with_exchange_timestamp(monkeypatch):
    from core import nobitex_ws

    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    nobitex_ws._process_publication(
        "public:orderbook-BTCUSDT",
        {"bids": [["100", "2"]], "asks": [["101", "2"]]},
    )
    before = nobitex_ws.get_nobitex_price_snapshot("BTC-USD")
    assert before["book_timestamp_source"] == "received_at"

    response = SimpleNamespace(
        raise_for_status=lambda: None,
        json=lambda: {"status": "ok", "BTCUSDT": {
            "lastUpdate": now_ms,
            "bids": [["100", "2"], ["99", "3"]],
            "asks": [["101", "2"], ["102", "3"]],
        }},
    )
    monkeypatch.setattr("core.nobitex_ws.requests.get", lambda *args, **kwargs: response)

    result = nobitex_ws.refresh_nobitex_orderbooks_rest(["BTCUSDT"], force=True)

    after = nobitex_ws.get_nobitex_price_snapshot("BTC-USD")
    assert result == {"status": "ok", "requested": 1, "updated": 1}
    assert after["book_timestamp_source"] == "exchange_last_update"
    assert after["book_transport_source"] == "rest_snapshot"

