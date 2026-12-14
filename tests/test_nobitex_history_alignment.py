from core import nobitex_fetcher


def test_nobitex_history_aligns_short_arrays_and_drops_incomplete_ohlc(monkeypatch):
    payload = {
        "s": "ok",
        "t": [1797242400, 1797243300],
        "o": ["100"],
        "h": ["102", "103"],
        "l": ["99", "100"],
        "c": ["101", "102"],
        "v": ["1", "2"],
    }

    def fake_get(url, params=None, symbol=None):
        return payload

    monkeypatch.setattr(nobitex_fetcher, "_get", fake_get)
    result = nobitex_fetcher.fetch_nobitex_history(
        "BTCUSDT",
        resolution="15",
        from_ts=1797242400,
        to_ts=1797243300,
    )

    assert result is not None
    assert len(result) == 1
    assert result.iloc[0]["open"] == 100
    assert result.iloc[0]["close"] == 101


def test_nobitex_history_keeps_aligned_valid_ohlcv_rows(monkeypatch):
    payload = {
        "s": "ok",
        "t": [1797242400, 1797243300],
        "o": ["100", "101"],
        "h": ["102", "103"],
        "l": ["99", "100"],
        "c": ["101", "102"],
        "v": ["1", "0"],
    }

    def fake_get(url, params=None, symbol=None):
        return payload

    monkeypatch.setattr(nobitex_fetcher, "_get", fake_get)
    result = nobitex_fetcher.fetch_nobitex_history(
        "BTCUSDT",
        resolution="15",
        from_ts=1797242400,
        to_ts=1797243300,
    )

    assert result is not None
    assert len(result) == 2
    assert result["volume"].tolist() == [1.0, 0.0]
