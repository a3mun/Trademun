from core import nobitex_fetcher


def payload():
    return {
        "status": "ok",
        "lastUpdate": 1797595200000,
        "lastTradePrice": "100.5",
        "bids": [["100", "2"], ["99", "3"]],
        "asks": [["101", "4"], ["102", "5"]],
    }


def test_nobitex_orderbook_uses_official_v3_endpoint_first(monkeypatch):
    calls = []

    def fake_get(url):
        calls.append(url)
        return payload()

    monkeypatch.setattr(nobitex_fetcher, "_get", fake_get)
    result = nobitex_fetcher.fetch_nobitex_orderbook("BTCUSDT")

    assert calls == [f"{nobitex_fetcher.NOBITEX_BASE}/v3/orderbook/BTCUSDT"]
    assert result is not None
    assert result["best_bid"] == 100
    assert result["best_ask"] == 101
    assert result["last_update"] == 1797595200000
    assert result["last_trade_price"] == 100.5


def test_nobitex_orderbook_falls_back_to_v2_when_v3_is_unavailable(monkeypatch):
    calls = []

    def fake_get(url):
        calls.append(url)
        return None if "/v3/" in url else payload()

    monkeypatch.setattr(nobitex_fetcher, "_get", fake_get)
    result = nobitex_fetcher.fetch_nobitex_orderbook("BTCUSDT")

    assert calls == [
        f"{nobitex_fetcher.NOBITEX_BASE}/v3/orderbook/BTCUSDT",
        f"{nobitex_fetcher.NOBITEX_BASE}/v2/orderbook/BTCUSDT",
    ]
    assert result is not None
    assert result["best_bid"] == 100
    assert result["best_ask"] == 101


def test_nobitex_orderbook_retains_twenty_validated_levels(monkeypatch):
    levels = [[str(100 - index), "2"] for index in range(25)]
    asks = [[str(101 + index), "3"] for index in range(25)]
    malformed = [["0", "1"], ["98"], ["97", "0"]]
    data = {"status": "ok", "bids": levels + malformed, "asks": asks + malformed}

    monkeypatch.setattr(nobitex_fetcher, "_get", lambda _url: data)
    result = nobitex_fetcher.fetch_nobitex_orderbook("BTCUSDT")

    assert result is not None
    assert len(result["bids"]) == 20
    assert len(result["asks"]) == 20
    assert result["bids"][0] == [100, 2]
    assert result["asks"][0] == [101, 3]
