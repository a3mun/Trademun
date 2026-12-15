import pandas as pd

import services.analyzer_service as analyzer_service
from core import data_fetcher


def test_sparkline_preserves_zero_volume_no_trade_candles(monkeypatch):
    frame = pd.DataFrame(
        {
            "close": [100.0, 101.0, 500.0, 102.0],
            "volume": [0.0, 2.0, 0.0, 3.0],
        }
    )
    monkeypatch.setattr(analyzer_service, "fetch_ohlcv", lambda *args, **kwargs: frame)
    monkeypatch.setattr(data_fetcher, "get_data_source", lambda *_args, **_kwargs: "nobitex")

    result = analyzer_service.sparkline("BTC-USD", "nobitex", "۱ دقیقه")

    assert result is not None
    assert result["close_series"] == [100.0, 101.0, 500.0, 102.0]
    assert result["price"] == 102.0


def test_sparkline_keeps_flat_no_trade_series(monkeypatch):
    frame = pd.DataFrame({"close": [100.0, 101.0], "volume": [0.0, 0.0]})
    monkeypatch.setattr(analyzer_service, "fetch_ohlcv", lambda *args, **kwargs: frame)
    monkeypatch.setattr(analyzer_service, "get_data_source", lambda *_args, **_kwargs: "nobitex")

    result = analyzer_service.sparkline("BTC-USD", "nobitex", "۱ دقیقه")

    assert result is not None
    assert result["close_series"] == [100.0, 101.0]
    assert result["price"] == 101.0
