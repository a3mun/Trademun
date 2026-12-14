import pandas as pd

import services.analyzer_service as analyzer_service


def test_sparkline_excludes_zero_volume_no_trade_candles(monkeypatch):
    frame = pd.DataFrame(
        {
            "close": [100.0, 101.0, 500.0, 102.0],
            "volume": [0.0, 2.0, 0.0, 3.0],
        }
    )
    monkeypatch.setattr(analyzer_service, "fetch_ohlcv", lambda *args, **kwargs: frame)
    monkeypatch.setattr(analyzer_service, "get_data_source", lambda *_args, **_kwargs: "nobitex")

    result = analyzer_service.sparkline("BTC-USD", "nobitex", "۱ دقیقه")

    assert result is not None
    assert result["close_series"] == [101.0, 102.0]
    assert result["price"] == 102.0


def test_sparkline_returns_none_when_all_candles_have_no_traded_volume(monkeypatch):
    frame = pd.DataFrame({"close": [100.0, 101.0], "volume": [0.0, 0.0]})
    monkeypatch.setattr(analyzer_service, "fetch_ohlcv", lambda *args, **kwargs: frame)

    result = analyzer_service.sparkline("BTC-USD", "nobitex", "۱ دقیقه")

    assert result is None
