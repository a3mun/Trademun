"""Canonical timeframe policy for Nobitex bot analysis.

The bot must consume only timeframes that Trademun's Swing analyzer exposes.
This module intentionally does not implement any analysis of its own.
"""
from core.contracts import TIMEFRAME_SPECS
from core.strategies import get_strategy

LOCKED_TIMEFRAMES = frozenset({"۱ دقیقه", "روزانه"})
ALLOWED_TIMEFRAMES = frozenset(
    timeframe
    for timeframe in get_strategy("swing").get("recommended_tfs", [])
    if timeframe in TIMEFRAME_SPECS and timeframe not in LOCKED_TIMEFRAMES
)
