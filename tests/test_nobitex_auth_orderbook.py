import requests

from core import nobitex_auth


def test_full_orderbook_uses_public_v3_without_credentials(monkeypatch):
    calls = []

    class Response:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"status": "ok", "bids": [], "asks": []}

    def fake_get(url, **kwargs):
        calls.append((url, kwargs))
        return Response()

    monkeypatch.setattr(nobitex_auth.requests, "get", fake_get)

    result = nobitex_auth.fetch_full_orderbook("BTCUSDT")

    assert result == {"status": "ok", "bids": [], "asks": []}
    assert len(calls) == 1
    assert calls[0][0] == f"{nobitex_auth.NOBITEX_BASE}/v3/orderbook/BTCUSDT"
    assert calls[0][1]["timeout"] == nobitex_auth.TIMEOUT
    assert "Authorization" not in calls[0][1].get("headers", {})


def test_full_orderbook_rejects_invalid_symbol_without_network(monkeypatch):
    monkeypatch.setattr(
        nobitex_auth.requests,
        "get",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("network must not be called")),
    )
    assert nobitex_auth.fetch_full_orderbook("BTC/USDT") is None


def test_full_orderbook_network_failure_returns_none(monkeypatch):
    monkeypatch.setattr(
        nobitex_auth.requests,
        "get",
        lambda *args, **kwargs: (_ for _ in ()).throw(requests.Timeout("timeout")),
    )
    assert nobitex_auth.fetch_full_orderbook("BTCUSDT") is None
