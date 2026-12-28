from datetime import datetime, timedelta, timezone

import pandas as pd

from core import data_fetcher, forex_fetcher, xaus_fetcher


def _biquote_bars(tf_seconds=60, count=25, *, include_tick_volume=True, include_volume=False):
    now = datetime.now(timezone.utc)
    last_open = int(now.timestamp()) // tf_seconds * tf_seconds - tf_seconds
    rows = []
    for index in range(count):
        row = {
            "openTime": (last_open - (count - index - 1) * tf_seconds) * 1000,
            "open": "2000", "high": "2010", "low": "1990", "close": "2005",
        }
        if include_volume:
            row["volume"] = "0"
        if include_tick_volume:
            row["tickVolume"] = "17"
        rows.append(row)
    return rows


def test_biquote_tick_volume_is_preserved_before_column_selection(monkeypatch):
    class FakeBiquote:
        def ohlc(self, *_args, **_kwargs):
            return _biquote_bars(include_tick_volume=True)

    monkeypatch.setattr(forex_fetcher, "Biquote", FakeBiquote)
    frame = forex_fetcher.fetch_forex_candles("XAU-USD", "۱ دقیقه")
    assert frame is not None and len(frame) == 25
    assert set(frame["volume"]) == {17}


def test_biquote_valid_ohlc_without_volume_is_not_discarded(monkeypatch):
    class FakeBiquote:
        def ohlc(self, *_args, **_kwargs):
            return _biquote_bars(include_tick_volume=False)

    monkeypatch.setattr(forex_fetcher, "Biquote", FakeBiquote)
    frame = forex_fetcher.fetch_forex_candles("XAU-USD", "۱ دقیقه")
    assert frame is not None and len(frame) == 25
    assert (frame["volume"] == 0).all()


def test_xaus_valid_ohlc_without_volume_is_retained_and_fresh(monkeypatch):
    now = datetime.now(timezone.utc)
    last_open = int(now.timestamp()) // 60 * 60 - 60
    points = [
        {"t": last_open - (24 - index) * 60, "o": 2000, "h": 2010, "l": 1990, "c": 2005}
        for index in range(25)
    ]

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "points": points,
                "updated_at": now.isoformat(),
                "data_state": {"status": "fresh", "as_of": now.isoformat(), "age_seconds": 0},
            }

    monkeypatch.setattr(xaus_fetcher.requests, "get", lambda *_args, **_kwargs: FakeResponse())
    frame = xaus_fetcher.fetch_xaus_candles("XAU-USD", "۱ دقیقه")
    assert frame is not None and len(frame) == 25
    assert (frame["volume"] == 0).all()


def test_xaus_stale_candles_are_rejected(monkeypatch):
    last_open = int((datetime.now(timezone.utc) - timedelta(minutes=20)).timestamp()) // 60 * 60
    points = [
        {"t": last_open - (24 - index) * 60, "o": 2000, "h": 2010, "l": 1990, "c": 2005, "v": 1}
        for index in range(25)
    ]

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "points": points,
                "updated_at": datetime.now(timezone.utc).isoformat(),
                "data_state": {"status": "stale", "as_of": last_open, "age_seconds": 1200},
            }

    monkeypatch.setattr(xaus_fetcher.requests, "get", lambda *_args, **_kwargs: FakeResponse())
    assert xaus_fetcher.fetch_xaus_candles("XAU-USD", "۱ دقیقه") is None


def test_xau_does_not_use_comex_futures_as_spot_fallback(monkeypatch):
    called = []
    monkeypatch.setattr(data_fetcher, "is_ohlcv_supported", lambda *_args: True)
    monkeypatch.setattr(forex_fetcher, "fetch_forex_candles", lambda *_args: None)
    monkeypatch.setattr(xaus_fetcher, "fetch_xaus_candles", lambda *_args: called.append(True))
    result = data_fetcher.fetch_history_by_source("XAU-USD", "1m", "5d", "forex", tf_name="۱ دقیقه")
    assert result is None
    assert called == []


def test_xau_primary_biquote_prevents_xaus_fallback(monkeypatch):
    primary = pd.DataFrame(
        {"open": [2000.0], "high": [2010.0], "low": [1990.0], "close": [2005.0], "volume": [1.0]},
        index=pd.date_range(end=datetime.now(timezone.utc), periods=1, freq="min"),
    )
    primary.attrs["data_provider"] = "biquote"\n    called = []
    monkeypatch.setattr(data_fetcher, "is_ohlcv_supported", lambda *_args: True)
    monkeypatch.setattr(forex_fetcher, "fetch_forex_candles", lambda *_args: primary)
    monkeypatch.setattr(xaus_fetcher, "fetch_xaus_candles", lambda *_args: called.append(True))
    result = data_fetcher.fetch_history_by_source("XAU-USD", "1m", "5d", "forex", tf_name="۱ دقیقه")
    assert result is primary
    assert data_fetcher.get_data_source(result) == "forex"
    assert result.attrs["data_provider"] == "biquote"
    assert called == []



def test_biquote_stale_candles_are_rejected(monkeypatch):
    class FakeBiquote:
        def ohlc(self, *_args, **_kwargs):
            old = _biquote_bars()
            for row in old:
                row["openTime"] -= 20 * 60 * 1000
            return old

    monkeypatch.setattr(forex_fetcher, "Biquote", FakeBiquote)
    assert forex_fetcher.fetch_forex_candles("XAU-USD", "۱ دقیقه") is None
