"""Trading calendar guards for instruments tied to traditional markets.

Crypto markets remain eligible every day. Tokenized precious-metal instruments
follow the Tehran Saturday/Sunday market closure policy requested by the product.
"""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

_TEHRAN = ZoneInfo("Asia/Tehran")
WEEKEND_CLOSED_SYMBOLS = frozenset({"XAUTUSDT", "PAXGUSDT"})


def is_traditional_market_closed(
    symbol: str,
    *,
    now: datetime | None = None,
) -> bool:
    """Return whether a traditional-market instrument is closed on Tehran weekend."""
    normalized = str(symbol or "").strip().upper()
    if normalized not in WEEKEND_CLOSED_SYMBOLS:
        return False

    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("timezone_aware_clock_required")

    return current.astimezone(_TEHRAN).weekday() in {5, 6}
