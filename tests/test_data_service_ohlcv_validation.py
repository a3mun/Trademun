import pandas as pd

from services.data_service import _validate_ohlcv


def _ohlcv(volumes):
    index = pd.date_range("2026-12-14T10:00:00Z", periods=len(volumes), freq="15min")
    rows = []
    for i, volume in enumerate(volumes):
        price = 100 + i
        rows.append({
            "open": price,
            "high": price + 2,
            "low": price - 1,
            "close": price + 1,
            "volume": volume,
        })
    return pd.DataFrame(rows, index=index)


def test_zero_volume_candle_is_preserved_for_no_trade_interval():
    frame = _ohlcv([1.0, 0.0, 2.0])

    result = _validate_ohlcv(frame, "15m", "nobitex")

    assert result is not None
    assert len(result) == 3
    assert result["volume"].tolist() == [1.0, 0.0, 2.0]


def test_negative_and_missing_volume_are_removed_but_zero_is_valid():
    frame = _ohlcv([0.0, -1.0, None])

    result = _validate_ohlcv(frame, "15m", "nobitex")

    assert result is not None
    assert len(result) == 1
    assert result["volume"].tolist() == [0.0]
