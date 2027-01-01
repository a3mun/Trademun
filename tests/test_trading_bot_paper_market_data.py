from datetime import datetime, timezone

import pandas as pd
import pytest

from services import trading_bot_paper_market_data as market_data
from services.data_service import _validate_ohlcv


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


@pytest.mark.parametrize("timeframe", ["4h", "240"])
def test_paper_adapter_rejects_four_hour_timeframe_outside_trademun_engine(timeframe):
    with pytest.raises(
        market_data.PaperMarketDataError,
        match="unsupported_paper_timeframe",
    ) as error:
        market_data.normalize_paper_timeframe(timeframe)

    assert error.value.code == "unsupported_paper_timeframe"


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
    monkeypatch.setattr(market_data, "fetch_nobitex_history", lambda *a, **k: frame(idx))
    monkeypatch.setattr(market_data, "fetch_ohlcv", lambda *a, **k: frame(idx))
    candles = market_data.get_closed_nobitex_candles_since(
        "BTCUSDT",
        "5m",
        since=datetime(2026, 12, 11, 10, 5, tzinfo=timezone.utc),
        now=datetime(2026, 12, 11, 10, 15, tzinfo=timezone.utc),
    )
    assert [candle.opened_at.minute for candle in candles] == [5, 10]
    assert [candle.closed_at.minute for candle in candles] == [10, 15]


def test_catchup_fails_closed_when_first_missing_candle_is_outside_cache(monkeypatch):
    idx = pd.to_datetime(
        ["2026-12-11T10:05:00Z", "2026-12-11T10:10:00Z"],
        utc=True,
    )
    monkeypatch.setattr(market_data, "fetch_nobitex_history", lambda *a, **k: frame(idx))
    monkeypatch.setattr(market_data, "fetch_ohlcv", lambda *a, **k: frame(idx))
    with pytest.raises(market_data.PaperMarketDataError, match="paper_market_data_gap_detected") as error:
        market_data.get_closed_nobitex_candles_since(
            "BTCUSDT",
            "5m",
            since=datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc),
            now=datetime(2026, 12, 11, 10, 15, tzinfo=timezone.utc),
        )
    assert error.value.code == "paper_market_data_gap_detected"
    assert error.value.diagnostics["expected_first_open"] == "2026-12-11T10:00:00+00:00"
    assert error.value.diagnostics["first_available_open"] == "2026-12-11T10:05:00+00:00"


def test_catchup_starts_at_next_boundary_for_mid_candle_watermark(monkeypatch):
    idx = pd.to_datetime(
        [
            "2026-12-11T10:00:00Z",
            "2026-12-11T10:05:00Z",
            "2026-12-11T10:10:00Z",
        ],
        utc=True,
    )
    monkeypatch.setattr(market_data, "fetch_nobitex_history", lambda *a, **k: frame(idx))
    monkeypatch.setattr(market_data, "fetch_ohlcv", lambda *a, **k: frame(idx))
    candles = market_data.get_closed_nobitex_candles_since(
        "BTCUSDT",
        "5m",
        since=datetime(2026, 12, 11, 10, 2, tzinfo=timezone.utc),
        now=datetime(2026, 12, 11, 10, 15, tzinfo=timezone.utc),
    )
    # The 10:00 candle was already in progress when the position opened.
    assert [candle.opened_at.minute for candle in candles] == [5, 10]


def test_catchup_uses_nobitex_hourly_half_hour_anchor(monkeypatch):
    idx = pd.to_datetime(
        [
            "2026-12-11T10:30:00Z",
            "2026-12-11T11:30:00Z",
            "2026-12-11T12:30:00Z",
        ],
        utc=True,
    )
    monkeypatch.setattr(market_data, "fetch_nobitex_history", lambda *a, **k: frame(idx))
    monkeypatch.setattr(market_data, "fetch_ohlcv", lambda *a, **k: frame(idx))
    candles = market_data.get_closed_nobitex_candles_since(
        "ETHUSDT",
        "1h",
        since=datetime(2026, 12, 11, 10, 46, tzinfo=timezone.utc),
        now=datetime(2026, 12, 11, 13, 30, tzinfo=timezone.utc),
    )
    assert [candle.opened_at for candle in candles] == [
        datetime(2026, 12, 11, 11, 30, tzinfo=timezone.utc),
        datetime(2026, 12, 11, 12, 30, tzinfo=timezone.utc),
    ]


def test_catchup_uses_nobitex_daily_2030_anchor(monkeypatch):
    idx = pd.to_datetime(
        [
            "2026-12-15T20:30:00Z",
            "2026-12-16T20:30:00Z",
            "2026-12-17T20:30:00Z",
        ],
        utc=True,
    )
    monkeypatch.setattr(market_data, "fetch_nobitex_history", lambda *a, **k: frame(idx))
    monkeypatch.setattr(market_data, "fetch_ohlcv", lambda *a, **k: frame(idx))
    candles = market_data.get_closed_nobitex_candles_since(
        "SOLUSDT",
        "1d",
        since=datetime(2026, 12, 15, 21, 0, tzinfo=timezone.utc),
        now=datetime(2026, 12, 18, 20, 30, tzinfo=timezone.utc),
    )
    assert [candle.opened_at for candle in candles] == [
        datetime(2026, 12, 16, 20, 30, tzinfo=timezone.utc),
        datetime(2026, 12, 17, 20, 30, tzinfo=timezone.utc),
    ]


def test_ohlcv_validation_matches_main_volume_and_candle_contract():
    index = pd.to_datetime(
        [
            "2026-12-12T00:00:00Z",
            "2026-12-12T00:00:00Z",
            "2026-12-12T00:15:00Z",
            "2026-12-12T00:30:00Z",
        ]
    )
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

    result = _validate_ohlcv(frame, "۱۵ دقیقه", "nobitex")

    assert result is not None
    assert len(result) == 1
    assert result["volume"].tolist() == [1]


def test_ohlcv_validation_excludes_zero_missing_and_negative_volume():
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

    result = _validate_ohlcv(frame, "۱۵ دقیقه", "nobitex")

    assert result is not None
    assert len(result) == 1
    assert result["volume"].tolist() == [5]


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

def test_paper_catchup_keeps_ohlc_when_nobitex_volume_is_missing(monkeypatch):
    idx = pd.to_datetime(
        ["2026-12-11T10:00:00Z", "2026-12-11T10:05:00Z", "2026-12-11T10:10:00Z"],
        utc=True,
    )
    candles_frame = frame(idx)
    candles_frame.loc[idx[1], "volume"] = float("nan")
    monkeypatch.setattr(market_data, "fetch_nobitex_history", lambda *a, **k: candles_frame)
    monkeypatch.setattr(market_data, "fetch_ohlcv", lambda *a, **k: frame(idx))
    candles = market_data.get_closed_nobitex_candles_since(
        "BTCUSDT",
        "5m",
        since=datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc),
        now=datetime(2026, 12, 11, 10, 15, tzinfo=timezone.utc),
    )
    assert [c.opened_at.minute for c in candles] == [0, 5, 10]
    assert candles[1].volume == "0"

def test_paper_catchup_recovers_when_analysis_cache_is_stale(monkeypatch):
    idx = pd.to_datetime(
        ["2026-12-11T10:00:00Z", "2026-12-11T10:05:00Z", "2026-12-11T10:10:00Z"],
        utc=True,
    )
    monkeypatch.setattr(
        market_data,
        "get_latest_closed_nobitex_candle",
        lambda *a, **k: (_ for _ in ()).throw(market_data.PaperMarketDataError("paper_market_data_stale")),
    )
    monkeypatch.setattr(market_data, "fetch_nobitex_history", lambda *a, **k: frame(idx))
    candles = market_data.get_closed_nobitex_candles_since(
        "BTCUSDT",
        "5m",
        since=datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc),
        now=datetime(2026, 12, 11, 10, 15, tzinfo=timezone.utc),
    )
    assert [c.opened_at.minute for c in candles] == [0, 5, 10]

def test_paper_catchup_returns_bounded_oldest_first_batch(monkeypatch):
    idx = pd.to_datetime(
        ["2026-12-11T10:00:00Z", "2026-12-11T10:05:00Z", "2026-12-11T10:10:00Z"],
        utc=True,
    )
    monkeypatch.setattr(market_data, "fetch_ohlcv", lambda *a, **k: frame(idx))
    monkeypatch.setattr(market_data, "fetch_nobitex_history", lambda *a, **k: frame(idx))
    candles = market_data.get_closed_nobitex_candles_since(
        "BTCUSDT",
        "5m",
        since=datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc),
        now=datetime(2026, 12, 11, 10, 15, tzinfo=timezone.utc),
        max_candles=2,
    )
    assert [c.opened_at.minute for c in candles] == [0, 5]



def test_ohlcv_validation_logs_duplicate_ohlc_and_volume_filters_separately(caplog):
    caplog.set_level("INFO")
    index = pd.to_datetime(
        [
            "2026-12-12T00:00:00Z",
            "2026-12-12T00:00:00Z",
            "2026-12-12T00:15:00Z",
            "2026-12-12T00:30:00Z",
            "2026-12-12T00:45:00Z",
        ]
    )
    frame = pd.DataFrame(
        {
            "open": [100, 100, 100, 100, 100],
            "high": [101, 101, 98, 101, 101],
            "low": [99, 99, 99, 99, 99],
            "close": [100, 100, 100, 100, 100],
            "volume": [1, 2, 5, 0, float("nan")],
        },
        index=index,
    )

    result = _validate_ohlcv(frame, "۱۵ دقیقه", "nobitex")

    assert result is not None
    assert len(result) == 1
    assert "candle filters duplicate=1 invalid_ohlc=1" in caplog.text
    assert "nonpositive_or_missing_volume=2 remaining=1" in caplog.text
