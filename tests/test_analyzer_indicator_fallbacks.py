import numpy as np
import pandas as pd

from core import analyzer


def _ohlcv(rows: int = 80) -> pd.DataFrame:
    x = np.arange(rows, dtype=float)
    close = 100.0 + x * 0.08 + np.sin(x / 3.0)
    return pd.DataFrame(
        {
            "open": close - 0.1,
            "high": close + 0.8,
            "low": close - 0.8,
            "close": close,
            "volume": np.full(rows, 1000.0),
        },
        index=pd.date_range("2026-01-01", periods=rows, freq="h", tz="UTC"),
    )


def test_unavailable_supertrend_and_bollinger_do_not_create_bullish_cues(monkeypatch):
    monkeypatch.setattr(analyzer.ta, "supertrend", lambda *args, **kwargs: None)
    monkeypatch.setattr(analyzer.ta, "bbands", lambda *args, **kwargs: None)

    enriched = analyzer.compute_indicators(_ohlcv())

    assert enriched["supertrend_dir"].iloc[-1] == 0.0
    assert np.isnan(enriched["bb_lower"].iloc[-1])
    assert np.isnan(enriched["bb_mid"].iloc[-1])
    assert np.isnan(enriched["bb_upper"].iloc[-1])

    trend = analyzer._analyze_trend(enriched)
    volatility = analyzer._analyze_volatility(enriched)

    assert not any("Supertrend" in reason for reason in trend["reasons"])
    assert not any("Bollinger" in reason for reason in volatility["reasons"])


def test_supertrend_exception_is_neutral_not_bullish(monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("indicator calculation failed")

    monkeypatch.setattr(analyzer.ta, "supertrend", fail)

    enriched = analyzer.compute_indicators(_ohlcv())

    assert enriched["supertrend_dir"].iloc[-1] == 0.0
    trend = analyzer._analyze_trend(enriched)
    assert not any("Supertrend صعودی" in reason for reason in trend["reasons"])


def test_insufficient_history_does_not_invent_supertrend_or_bollinger_values():
    enriched = analyzer.compute_indicators(_ohlcv(8))

    assert enriched["supertrend_dir"].iloc[-1] == 0.0
    assert enriched["willr"].iloc[-1] == -50.0
    assert np.isnan(enriched["bb_lower"].iloc[-1])
    assert np.isnan(enriched["bb_upper"].iloc[-1])



def test_tsetmc_session_multiplier_does_not_assume_fixed_utc_hours():
    multiplier, label = analyzer._get_session_multiplier("tsetmc")

    assert multiplier == 1.0
    assert "بدون ضریب سشن" in label



def test_synthetic_volume_path_does_not_recursively_recompute_indicators(monkeypatch):
    frame = _ohlcv().drop(columns=["volume"])
    original = analyzer.compute_indicators
    calls = 0

    def counted(data):
        nonlocal calls
        calls += 1
        return original(data)

    monkeypatch.setattr(analyzer, "compute_indicators", counted)
    enriched = analyzer.compute_indicators(frame)

    assert calls == 1
    assert enriched["volume"].sum() > 0
    assert "obv" in enriched.columns
    assert "cmf" in enriched.columns
    assert "mfi" in enriched.columns

def test_synthetic_range_proxy_never_votes_as_traded_volume():
    frame = _ohlcv().drop(columns=["volume"])
    enriched = analyzer.compute_indicators(frame)

    assert enriched["volume_is_synthetic"].all()
    assert enriched["volume"].sum() > 0  # retained only as a non-trading proxy

    volume = analyzer._analyze_volume(enriched, market_type="futures")

    assert volume["vote"] == 0
    assert volume["score"] == 0.0
    assert volume["details"]["has_volume"] is False
    assert volume["details"]["volume_is_synthetic"] is True
    assert not any(
        reason.startswith(("OBV", "CMF=", "MFI=", "CVD"))
        for reason in volume["reasons"]
    )
