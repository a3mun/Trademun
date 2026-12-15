from datetime import datetime, timezone

import pandas as pd
import pytest

from services import trading_bot_paper_market_data as market_data


def frame(index, *, source="nobitex", invalid=False):
    rows = [
        {"open": 100, "high": 106 if not invalid else 95, "low": 99, "close": 104, "volume": 12},
        {"open": 104, "high": 108, "low": 103, "close": 107, "volume": 14},
        {"open": 107, "high": 111, "low": 106, "close": 110, "volume": 16},
    ][: len(index)]
    result = pd.DataFrame(rows, index=index)
    result.attrs["data_source"] = source
    return result


def test_adapter_uses_latest_closed_candle_and_ignores_incomplete(monkeypatch):
    idx = pd.to_datetime(
        ["2026-12-11T10:00:00Z", "2026-12-11T10:05:00Z", "2026-12-11T10:10:00Z"],
        utc=True,
    )
    monkeypatch.setattr(market_data, "fetch_ohlcv", lambda *a, **k: frame(idx))
    now = datetime(2026, 12, 11, 10, 12, 30, tzinfo=timezone.utc)
    candle = market_data.get_latest_closed_nobitex_candle(
        "BTCUSDT", "۵ دقیقه", now=now
    )
    assert candle.source == "nobitex"
    assert candle.symbol == "BTCUSDT"
    assert candle.opened_at == datetime(2026, 12, 11, 10, 5, tzinfo=timezone.utc)
    assert candle.closed_at == datetime(2026, 12, 11, 10, 10, tzinfo=timezone.utc)
    assert candle.close == "107"


def test_adapter_rejects_fallback_candles(monkeypatch):
    idx = pd.to_datetime(["2026-12-11T10:00:00Z"], utc=True)
    monkeypatch.setattr(
        market_data, "fetch_ohlcv", lambda *a, **k: frame(idx, source="bitpin")
    )
    with pytest.raises(market_data.PaperMarketDataError, match="wrong_source"):
        market_data.get_latest_closed_nobitex_candle(
            "BTCUSDT", "۵ دقیقه",
            now=datetime(2026, 12, 11, 10, 10, tzinfo=timezone.utc),
        )


def test_adapter_rejects_stale_candles(monkeypatch):
    idx = pd.to_datetime(["2026-12-11T10:00:00Z"], utc=True)
    monkeypatch.setattr(market_data, "fetch_ohlcv", lambda *a, **k: frame(idx))
    with pytest.raises(market_data.PaperMarketDataError, match="stale"):
        market_data.get_latest_closed_nobitex_candle(
            "BTCUSDT", "۵ دقیقه",
            now=datetime(2026, 12, 11, 10, 30, tzinfo=timezone.utc),
        )


def test_adapter_rejects_naive_candle_timestamps(monkeypatch):
    idx = pd.DatetimeIndex(["2026-12-11T10:00:00"])
    monkeypatch.setattr(market_data, "fetch_ohlcv", lambda *a, **k: frame(idx))
    with pytest.raises(
        market_data.PaperMarketDataError,
        match="timezone_aware_candle_timestamp_required",
    ):
        market_data.get_latest_closed_nobitex_candle(
            "BTCUSDT", "۵ دقیقه",
            now=datetime(2026, 12, 11, 10, 10, tzinfo=timezone.utc),
        )


def test_adapter_rejects_invalid_ohlc(monkeypatch):
    idx = pd.to_datetime(["2026-12-11T10:00:00Z"], utc=True)
    monkeypatch.setattr(
        market_data, "fetch_ohlcv", lambda *a, **k: frame(idx, invalid=True)
    )
    with pytest.raises(market_data.PaperMarketDataError, match="invalid_candle_ohlc"):
        market_data.get_latest_closed_nobitex_candle(
            "BTCUSDT", "۵ دقیقه",
            now=datetime(2026, 12, 11, 10, 10, tzinfo=timezone.utc),
        )


def test_adapter_maps_nobitex_pair_to_internal_ohlcv_ticker(monkeypatch):
    idx = pd.to_datetime(["2026-12-11T10:00:00Z"], utc=True)
    calls = []

    def fake_fetch(ticker, *args, **kwargs):
        calls.append(ticker)
        return frame(idx)

    monkeypatch.setattr(market_data, "fetch_ohlcv", fake_fetch)
    candle = market_data.get_latest_closed_nobitex_candle(
        "BTCUSDT", "5m",
        now=datetime(2026, 12, 11, 10, 10, tzinfo=timezone.utc),
    )
    assert calls == ["BTC-USD"]
    assert candle.symbol == "BTCUSDT"


def test_catchup_returns_all_consecutive_closed_candles_after_watermark(monkeypatch):
    idx = pd.to_datetime(
        [
            "2026-12-11T10:00:00Z",
            "2026-12-11T10:05:00Z",
            "2026-12-11T10:10:00Z",
        ],
        utc=True,
    )
    monkeypatch.setattr(market_data, "fetch_ohlcv", lambda *a, **k: frame(idx))
    candles = market_data.get_closed_nobitex_candles_since(
        "BTCUSDT",
        "5m",
        since=datetime(2026, 12, 11, 10, 5, tzinfo=timezone.utc),
        now=datetime(2026, 12, 11, 10, 15, tzinfo=timezone.utc),
    )
    assert [candle.opened_at.minute for candle in candles] == [5, 10]
    assert [candle.closed_at.minute for candle in candles] == [10, 15]


def test_catchup_uses_nobitex_exchange_grid_for_half_hour_offset_hourly_candles(monkeypatch):
    idx = pd.to_datetime(
        [
            "2026-12-11T06:30:00Z",
            "2026-12-11T07:30:00Z",
            "2026-12-11T08:30:00Z",
        ],
        utc=True,
    )
    monkeypatch.setattr(market_data, "fetch_ohlcv", lambda *a, **k: frame(idx))
    candles = market_data.get_closed_nobitex_candles_since(
        "ETHUSDT",
        "۱ ساعت",
        since=datetime(2026, 12, 11, 7, 46, tzinfo=timezone.utc),
        now=datetime(2026, 12, 11, 9, 31, tzinfo=timezone.utc),
    )
    assert [candle.opened_at for candle in candles] == [
        datetime(2026, 12, 11, 7, 30, tzinfo=timezone.utc),
        datetime(2026, 12, 11, 8, 30, tzinfo=timezone.utc),
    ]


def test_catchup_still_fails_closed_for_missing_bar_on_offset_hourly_grid(monkeypatch):
    idx = pd.to_datetime(["2026-12-11T08:30:00Z"], utc=True)
    monkeypatch.setattr(market_data, "fetch_ohlcv", lambda *a, **k: frame(idx))
    with pytest.raises(market_data.PaperMarketDataError, match="paper_market_data_gap_detected"):
        market_data.get_closed_nobitex_candles_since(
            "ETHUSDT",
            "۱ ساعت",
            since=datetime(2026, 12, 11, 7, 46, tzinfo=timezone.utc),
            now=datetime(2026, 12, 11, 9, 31, tzinfo=timezone.utc),
        )


def test_catchup_fails_closed_when_first_missing_candle_is_outside_cache(monkeypatch):
    idx = pd.to_datetime(
        ["2026-12-11T10:05:00Z", "2026-12-11T10:10:00Z"],
        utc=True,
    )
    monkeypatch.setattr(market_data, "fetch_ohlcv", lambda *a, **k: frame(idx))
    with pytest.raises(market_data.PaperMarketDataError, match="paper_market_data_gap_detected"):
        market_data.get_closed_nobitex_candles_since(
            "BTCUSDT",
            "5m",
            since=datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc),
            now=datetime(2026, 12, 11, 10, 15, tzinfo=timezone.utc),
        )


def test_ohlcv_validation_reports_each_drop_reason(caplog):
    import pandas as pd
    import logging

    from services.data_service import _validate_ohlcv

    index = pd.to_datetime([
        "2026-12-12T00:00:00Z",
        "2026-12-12T00:00:00Z",
        "2026-12-12T00:15:00Z",
        "2026-12-12T00:30:00Z",
    ])
    frame = pd.DataFrame(
        {
            "open": [100, 100, 100, 100],
            "high": [101, 101, 99, 101],
            "low": [99, 99, 100, 99],
            "close": [100, 100, 100, 100],
            "volume": [1, 1, 1, -1],
        },
        index=index,
    )

    with caplog.at_level(logging.INFO, logger="services.data_service"):
        result = _validate_ohlcv(frame, "۱۵ دقیقه", "nobitex")

    assert result is not None
    assert len(result) == 1
    assert "duplicate=1" in caplog.text
    assert "invalid_ohlc=1" in caplog.text
    assert "negative_volume=1" in caplog.text
    assert "remaining=1" in caplog.text

def test_ohlcv_validation_keeps_zero_volume_but_drops_missing_and_negative(caplog):
    import logging
    import pandas as pd

    from services.data_service import _validate_ohlcv

    index = pd.date_range("2026-12-12T00:00:00Z", periods=4, freq="15min")
    frame = pd.DataFrame(
        {
            "open": [100, 100, 100, 100],
            "high": [101, 101, 101, 101],
            "low": [99, 99, 99, 99],
            "close": [100, 100, 100, 100],
            "volume": [0, 5, float("nan"), -1],
        },
        index=index,
    )

    with caplog.at_level(logging.INFO, logger="services.data_service"):
        result = _validate_ohlcv(frame, "۱۵ دقیقه", "nobitex")

    assert result is not None
    assert len(result) == 2
    assert (result["volume"] == 0).sum() == 1
    assert "negative_volume=1" in caplog.text
    assert "missing_volume=1" in caplog.text
    assert "remaining=2" in caplog.text


def test_nobitex_history_aligns_short_volume_array_to_candles(monkeypatch):
    import pandas as pd
    from core import nobitex_fetcher

    payload = {
        "s": "ok",
        "t": [1797033600, 1797034500, 1797035400],
        "o": [100, 101, 102],
        "h": [101, 102, 103],
        "l": [99, 100, 101],
        "c": [100, 101, 102],
        "v": [10],
    }
    monkeypatch.setattr(nobitex_fetcher, "_get", lambda *args, **kwargs: payload)

    result = nobitex_fetcher.fetch_nobitex_history(
        "BTCUSDT",
        resolution="15",
        from_ts=1797033600,
        to_ts=1797035400,
    )

    assert result is not None
    assert len(result) == 3
    assert result.iloc[0]["volume"] == 10
    assert pd.isna(result.iloc[1]["volume"])
    assert pd.isna(result.iloc[2]["volume"])
