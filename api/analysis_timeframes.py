"""Helpers for stable multi-timeframe analysis stream ordering."""
from __future__ import annotations

from collections.abc import Iterable


def prioritize_timeframes(selected_timeframe: str, timeframes: Iterable[str]) -> list[str]:
    """Keep every supported timeframe once, moving the selected one to the front."""
    ordered = list(dict.fromkeys(
        timeframe for timeframe in timeframes
        if isinstance(timeframe, str) and timeframe
    ))
    if selected_timeframe in ordered:
        ordered.remove(selected_timeframe)
        ordered.insert(0, selected_timeframe)
    return ordered
