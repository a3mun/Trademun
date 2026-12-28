from core import nobitex_auth


def test_legacy_full_orderbook_uses_public_v3_without_api_key(monkeypatch):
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
    monkeypatch.setattr(
        nobitex_auth,
        "has_api_keys",
        lambda: (_ for _ in ()).throw(AssertionError("API key must not be used")),
    )

    result = nobitex_auth.fetch_full_orderbook("BTCUSDT")

    assert result == {"status": "ok", "bids": [], "asks": []}
    assert len(calls) == 1
    assert calls[0][0] == f"{nobitex_auth.NOBITEX_BASE}/v3/orderbook/BTCUSDT"
