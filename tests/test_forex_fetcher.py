import pandas as pd

from core import forex_fetcher


def test_tick_volume_is_preserved_when_exchange_volume_is_zero(monkeypatch):
    bars = []
    start = pd.Timestamp("2026-01-01T00:00:00Z")
    for index in range(25):
        price = 1.1 + index * 0.001
        bars.append(
            {
                "openTime": (start + pd.Timedelta(minutes=index)).isoformat(),
                "open": price,
                "high": price + 0.002,
                "low": price - 0.002,
                "close": price + 0.001,
                "volume": 0,
                "tickVolume": index + 1,
            }
        )

    class FakeBiquote:
        def ohlc(self, _symbol, interval, limit):
            assert interval == "1m"
            assert limit == 500
            return bars

    monkeypatch.setattr(forex_fetcher, "Biquote", FakeBiquote)
    monkeypatch.setattr(forex_fetcher, "_to_biquote", lambda _ticker: "EURUSD")

    result = forex_fetcher.fetch_forex_candles("EUR-USD", "۱ دقیقه")

    assert result is not None
    assert len(result) == 25
    assert result["volume"].tolist() == list(range(1, 26))
