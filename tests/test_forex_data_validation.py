import pandas as pd

from services.data_service import _validate_ohlcv


def _valid_frame(volumes):
    return pd.DataFrame(
        {
            "open": [2000.0] * len(volumes),
            "high": [2010.0] * len(volumes),
            "low": [1990.0] * len(volumes),
            "close": [2005.0] * len(volumes),
            "volume": volumes,
        },
        index=pd.date_range("2026-12-28T10:00:00Z", periods=len(volumes), freq="min"),
    )


def test_forex_valid_candles_with_zero_or_missing_volume_are_retained():
    result = _validate_ohlcv(_valid_frame([0, None, 17]), "۱ دقیقه", "forex")

    assert result is not None
    assert len(result) == 3
    assert result["volume"].tolist() == [0.0, 0.0, 17.0]


def test_non_forex_sources_keep_positive_volume_filter():
    result = _validate_ohlcv(_valid_frame([0, None, 17]), "۱ دقیقه", "nobitex")

    assert result is not None
    assert len(result) == 1
    assert result["volume"].tolist() == [17]


def test_forex_negative_volume_is_rejected_without_dropping_valid_zero_volume():
    result = _validate_ohlcv(_valid_frame([-1, 0, 17]), "۱ دقیقه", "forex")

    assert result is not None
    assert result["volume"].tolist() == [0.0, 17.0]
