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


def test_deployed_analyzer_baseline_computes_core_indicators_without_mutating_input():
    frame = _ohlcv()
    enriched = analyzer.compute_indicators(frame)

    assert enriched is not frame
    assert len(enriched) == len(frame)
    assert {"rsi", "atr", "supertrend_dir", "bb_lower", "bb_mid", "bb_upper"}.issubset(
        enriched.columns
    )
    assert frame.columns.tolist() == ["open", "high", "low", "close", "volume"]
