"""Reference-market trading calendar for gold-backed instruments.

XAUT/PAXG follow a conservative CME Globex gold reference session, not
Tehran weekdays. Crypto markets remain 24/7. This calendar is an entry guard;
quote/candle freshness and exchange market status are checked independently.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

_CHICAGO = ZoneInfo("America/Chicago")
_GOLD_REFERENCE_SYMBOLS = frozenset({"XAUTUSDT", "PAXGUSDT"})
_GOLD_REFERENCE_NAME = "CME Globex Gold reference"


def _observed(day: date) -> date:
    if day.weekday() == 5:
        return day - timedelta(days=1)
    if day.weekday() == 6:
        return day + timedelta(days=1)
    return day


def _nth_weekday(year: int, month: int, weekday: int, occurrence: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (occurrence - 1))


def _last_weekday(year: int, month: int, weekday: int) -> date:
    last = date(year, month + 1, 1) - timedelta(days=1) if month < 12 else date(year, 12, 31)
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def _easter_sunday(year: int) -> date:
    """Gregorian Easter date (Meeus/Jones/Butcher algorithm)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return date(year, month, day)


def _gold_reference_holidays(year: int) -> set[date]:
    """Full-day CME-style gold reference holidays; quote freshness handles early closes."""
    return {
        _observed(date(year, 1, 1)),
        _nth_weekday(year, 1, 0, 3),
        _nth_weekday(year, 2, 0, 3),
        _easter_sunday(year) - timedelta(days=2),
        _last_weekday(year, 5, 0),
        _observed(date(year, 6, 19)),
        _observed(date(year, 7, 4)),
        _nth_weekday(year, 9, 0, 1),
        _nth_weekday(year, 11, 3, 4),
        _observed(date(year, 12, 25)),
    }


def _is_gold_reference_closed(now: datetime) -> tuple[bool, str | None]:
    local = now.astimezone(_CHICAGO)
    local_time = local.timetz().replace(tzinfo=None)

    # Globex gold: Sunday 17:00 through Friday 16:00, Chicago time.
    session_date = local.date() + (timedelta(days=1) if local_time >= time(17, 0) else timedelta())
    if session_date.weekday() >= 5:
        return True, "weekly_session_closed"

    if time(16, 0) <= local_time < time(17, 0):
        return True, "daily_maintenance"

    holidays: set[date] = set()
    for year in (session_date.year - 1, session_date.year, session_date.year + 1):
        holidays.update(_gold_reference_holidays(year))
    if session_date in holidays:
        return True, "global_market_holiday"
    return False, None


def is_traditional_market_closed(symbol: str, *, now: datetime | None = None) -> bool:
    """Return whether the symbol's global gold reference market is closed."""
    normalized = str(symbol or "").strip().upper()
    if normalized not in _GOLD_REFERENCE_SYMBOLS:
        return False
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("timezone_aware_clock_required")
    return _is_gold_reference_closed(current)[0]


def get_market_calendar_status(
    symbols: list[str] | tuple[str, ...], *, now: datetime | None = None
) -> dict[str, Any]:
    """Build a UI projection for selected symbols; it does not assert quote freshness."""
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("timezone_aware_clock_required")
    current = current.astimezone(timezone.utc)
    markets = []
    for raw in symbols:
        symbol = str(raw or "").strip().upper()
        if not symbol:
            continue
        if symbol in _GOLD_REFERENCE_SYMBOLS:
            closed, reason = _is_gold_reference_closed(current)
            markets.append({
                "symbol": symbol,
                "reference_market": _GOLD_REFERENCE_NAME,
                "is_closed": closed,
                "closure_reason": reason,
            })
        else:
            markets.append({
                "symbol": symbol,
                "reference_market": "24/7 crypto",
                "is_closed": False,
                "closure_reason": None,
            })
    return {
        "observed_at": current.isoformat(),
        "timezone": "America/Chicago",
        "calendar_source": "CME Globex Gold Futures (GC)",
        "holiday_policy": "conservative_rule_based_us_exchange_holidays",
        "markets": markets,
        "quote_freshness_checked": False,
    }
