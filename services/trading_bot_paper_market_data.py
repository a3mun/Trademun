"""Closed-candle adapter over Trademun's shared OHLCV cache.

Paper processing accepts only candles tagged as originating from Nobitex.
Fallback candles, incomplete bars, naive timestamps, and stale data fail closed.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import re
from typing import Any

from core.contracts import TIMEFRAME_SPECS, get_tf_spec
from core.data_fetcher import get_data_source
from core.nobitex_fetcher import TIMEFRAME_MAP, fetch_nobitex_history, map_nobitex_to_symbol
from services.data_service import fetch_ohlcv


class PaperMarketDataError(ValueError):
    """Market data is missing, stale, incomplete, or not from the requested venue."""

    def __init__(self, code: str, *, diagnostics: dict[str, Any] | None = None):
        super().__init__(code)
        self.code = str(code)[:80]
        self.diagnostics = diagnostics or {}


@dataclass(frozen=True)
class ClosedMarketCandle:
    symbol: str
    timeframe: str
    source: str
    opened_at: datetime
    closed_at: datetime
    open: str
    high: str
    low: str
    close: str
    volume: str


def normalize_paper_timeframe(timeframe: str) -> str:
    """Normalize supported API aliases (5m/1h/1d) to Trademun timeframe labels."""
    value = str(timeframe or "").strip()
    if value in TIMEFRAME_SPECS:
        return value
    for name, spec in TIMEFRAME_SPECS.items():
        if value in {spec.interval, spec.udf_res, spec.bitpin_res, spec.wallex_res}:
            return name
    raise PaperMarketDataError("unsupported_paper_timeframe")


def _interval_seconds(timeframe: str) -> int:
    canonical = normalize_paper_timeframe(timeframe)
    spec = get_tf_spec(canonical)
    match = re.fullmatch(r"(\d+)([mhd])", spec.interval)
    if not match:
        raise PaperMarketDataError("unsupported_paper_timeframe")
    amount = int(match.group(1))
    unit = {"m": 60, "h": 3600, "d": 86400}[match.group(2)]
    seconds = amount * unit
    if seconds <= 0 or seconds > 86400:
        raise PaperMarketDataError("unsupported_paper_timeframe")
    return seconds


def _decimal_string(value: Any, field: str, *, positive: bool = False) -> str:
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise PaperMarketDataError(f"invalid_candle_{field}") from exc
    if not number.is_finite() or (positive and number <= 0):
        raise PaperMarketDataError(f"invalid_candle_{field}")
    return format(number, "f")


def get_closed_nobitex_candles_since(
    symbol: str,
    timeframe: str,
    *,
    since: datetime,
    now: datetime | None = None,
    max_stale_intervals: int = 2,
    max_candles: int = 100,
) -> list[ClosedMarketCandle]:
    """Return a bounded oldest-first batch of consecutive closed Nobitex candles.

    The complete range is validated for freshness and gaps before the oldest
    batch is returned. Remaining candles are processed on subsequent cycles.
    """
    if not isinstance(since, datetime) or since.tzinfo is None or since.utcoffset() is None:
        raise PaperMarketDataError("timezone_aware_watermark_required")
    if not isinstance(max_candles, int) or not 1 <= max_candles <= 500:
        raise PaperMarketDataError("invalid_catchup_limit")
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise PaperMarketDataError("timezone_aware_clock_required")
    current = current.astimezone(timezone.utc)
    watermark = since.astimezone(timezone.utc)
    market = str(symbol or "").strip().upper()
    interval = _interval_seconds(timeframe)
    canonical_timeframe = normalize_paper_timeframe(timeframe)
    # Reuse the normal shared cache to avoid querying Nobitex every minute when
    # no new candle has closed since the last successful position update.
    latest_cached: ClosedMarketCandle | None
    try:
        latest_cached = get_latest_closed_nobitex_candle(
            market, canonical_timeframe, now=current,
            max_stale_intervals=max_stale_intervals,
        )
    except PaperMarketDataError:
        # The analysis cache may have discarded zero-volume bars and become
        # stale. The direct paper-only OHLC fetch below can still recover them.
        latest_cached = None
    interval_delta = timedelta(seconds=interval)
    cached_phase = (
        latest_cached.opened_at.astimezone(timezone.utc)
        if latest_cached is not None else None
    )
    if cached_phase is not None:
        watermark_delta = watermark - cached_phase
        next_expected_open = cached_phase + (
            -((-watermark_delta) // interval_delta)
        ) * interval_delta
        if next_expected_open < watermark:
            next_expected_open += interval_delta
        if current < next_expected_open + interval_delta:
            return []
    # Paper position management needs every OHLC candle since its watermark.
    # The general analysis fetcher intentionally drops zero/missing-volume bars;
    # that creates artificial timestamp gaps even though OHLC is sufficient for
    # stop/target simulation. Fetch the requested Nobitex range directly and
    # normalize missing volume to zero without relaxing the analysis pipeline.
    resolution = TIMEFRAME_MAP.get(TIMEFRAME_SPECS[canonical_timeframe].interval)
    if not resolution:
        raise PaperMarketDataError("unsupported_nobitex_resolution")
    from_ts = max(0, int(watermark.timestamp()) - interval)
    to_ts = int(current.timestamp())
    frame = fetch_nobitex_history(market, resolution, from_ts=from_ts, to_ts=to_ts)
    if frame is None or getattr(frame, "empty", True):
        raise PaperMarketDataError("paper_market_data_unavailable")
    required = {"open", "high", "low", "close"}
    if not required.issubset(set(frame.columns)):
        raise PaperMarketDataError("paper_market_data_incomplete")

    # UDF returns UTC candle-open timestamps. Reject naive timestamps and
    # malformed OHLC; volume is informational for this paper position engine.
    closed_rows: list[tuple[datetime, Any]] = []
    for index, row in frame.iterrows():
        opened = index.to_pydatetime() if hasattr(index, "to_pydatetime") else index
        if not isinstance(opened, datetime) or opened.tzinfo is None or opened.utcoffset() is None:
            raise PaperMarketDataError("timezone_aware_candle_timestamp_required")
        opened = opened.astimezone(timezone.utc)
        closed_at = opened + timedelta(seconds=interval)
        if closed_at <= current:
            closed_rows.append((opened, row))
    if not closed_rows:
        raise PaperMarketDataError("no_closed_candle_available")
    latest_opened, latest_row = max(closed_rows, key=lambda item: item[0])
    if cached_phase is not None and (latest_opened - cached_phase) % interval_delta != timedelta(0):
        raise PaperMarketDataError("paper_market_data_phase_mismatch")
    latest_closed_at = latest_opened + timedelta(seconds=interval)
    if current - latest_closed_at > timedelta(seconds=interval * max_stale_intervals):
        raise PaperMarketDataError("paper_market_data_stale")

    # Nobitex candle opens are exchange-aligned, not necessarily aligned to
    # UTC epoch boundaries (e.g. hourly bars at :30 and daily bars at 20:30).
    # Derive the interval phase from the latest validated candle.
    interval_delta = timedelta(seconds=interval)
    phase_anchor = latest_opened
    watermark_delta = watermark - phase_anchor
    steps = -((-watermark_delta) // interval_delta)
    expected_open = phase_anchor + steps * interval_delta
    candles: list[ClosedMarketCandle] = []
    for index, row in frame.iterrows():
        opened = index.to_pydatetime() if hasattr(index, "to_pydatetime") else index
        if not isinstance(opened, datetime) or opened.tzinfo is None or opened.utcoffset() is None:
            raise PaperMarketDataError("timezone_aware_candle_timestamp_required")
        opened = opened.astimezone(timezone.utc)
        closed_at = opened + timedelta(seconds=interval)
        # Never replay the candle that was already in progress at entry: its
        # high/low may have occurred before the position existed.
        if opened < expected_open or closed_at > current:
            continue
        values = {
            name: _decimal_string(row[name], name, positive=True)
            for name in ("open", "high", "low", "close")
        }
        try:
            raw_volume = row.get("volume", 0)
            volume_number = Decimal(str(raw_volume))
            values["volume"] = (
                format(volume_number, "f")
                if volume_number.is_finite() and volume_number >= 0
                else "0"
            )
        except (AttributeError, InvalidOperation, TypeError, ValueError):
            values["volume"] = "0"
        high, low = Decimal(values["high"]), Decimal(values["low"])
        open_price, close_price = Decimal(values["open"]), Decimal(values["close"])
        if (
            high < low or high < open_price or high < close_price
            or low > open_price or low > close_price
            or Decimal(values["volume"]) < 0
        ):
            raise PaperMarketDataError("invalid_candle_ohlc")
        candles.append(ClosedMarketCandle(
            symbol=market,
            timeframe=canonical_timeframe,
            source="nobitex",
            opened_at=opened,
            closed_at=closed_at,
            **values,
        ))

    candles.sort(key=lambda candle: candle.opened_at)
    if not candles:
        return []
    if candles[-1].opened_at != latest_opened:
        raise PaperMarketDataError("paper_market_data_tail_mismatch")
    if candles[0].opened_at > expected_open:
        raise PaperMarketDataError(
            "paper_market_data_gap_detected",
            diagnostics={
                "expected_first_open": expected_open.isoformat(),
                "first_available_open": candles[0].opened_at.isoformat(),
                "last_available_open": candles[-1].opened_at.isoformat(),
                "available_candle_count": len(candles),
                "timeframe": canonical_timeframe,
                "symbol": market,
            },
        )
    for previous, following in zip(candles, candles[1:]):
        if following.opened_at - previous.opened_at != timedelta(seconds=interval):
            raise PaperMarketDataError(
                "paper_market_data_gap_detected",
                diagnostics={
                    "expected_next_open": (previous.opened_at + timedelta(seconds=interval)).isoformat(),
                    "next_available_open": following.opened_at.isoformat(),
                    "last_available_open": candles[-1].opened_at.isoformat(),
                    "available_candle_count": len(candles),
                    "timeframe": canonical_timeframe,
                    "symbol": market,
                },
            )
    # Process long backlogs in bounded oldest-first batches. The entire
    # range above has already been checked for gaps and a fresh tail, so this
    # does not skip a candle; the persisted watermark resumes the next batch.
    return candles[:max_candles]


def get_latest_closed_nobitex_candle(
    symbol: str,
    timeframe: str,
    *,
    now: datetime | None = None,
    max_stale_intervals: int = 2,
) -> ClosedMarketCandle:
    """Read one fresh, fully closed Nobitex candle via the existing shared data service."""
    market = str(symbol or "").strip().upper()
    if not market or len(market) > 32:
        raise PaperMarketDataError("invalid_paper_symbol")
    interval = _interval_seconds(timeframe)
    if not isinstance(max_stale_intervals, int) or not 1 <= max_stale_intervals <= 3:
        raise PaperMarketDataError("invalid_staleness_policy")
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise PaperMarketDataError("timezone_aware_clock_required")
    current = current.astimezone(timezone.utc)

    canonical_timeframe = normalize_paper_timeframe(timeframe)
    # Persisted paper positions use exchange pair symbols (BTCUSDT), while
    # Trademun OHLCV expects internal tickers (BTC-USD). Resolve explicitly.
    data_ticker = map_nobitex_to_symbol(market) or market
    frame = fetch_ohlcv(data_ticker, canonical_timeframe, source="nobitex", use_cache=True)
    if frame is None or getattr(frame, "empty", True):
        raise PaperMarketDataError("paper_market_data_unavailable")
    if get_data_source(frame, "") != "nobitex":
        raise PaperMarketDataError("paper_market_data_wrong_source")

    required = {"open", "high", "low", "close", "volume"}
    if not required.issubset(set(frame.columns)):
        raise PaperMarketDataError("paper_market_data_incomplete")

    # UDF history timestamps are UTC candle-open times. A naive index is not
    # silently interpreted using the host's local timezone.
    closed_rows: list[tuple[datetime, Any]] = []
    for index, row in frame.iterrows():
        try:
            opened = index.to_pydatetime() if hasattr(index, "to_pydatetime") else index
        except Exception as exc:
            raise PaperMarketDataError("invalid_candle_timestamp") from exc
        if not isinstance(opened, datetime) or opened.tzinfo is None or opened.utcoffset() is None:
            raise PaperMarketDataError("timezone_aware_candle_timestamp_required")
        opened = opened.astimezone(timezone.utc)
        closed_at = opened + timedelta(seconds=interval)
        if closed_at <= current:
            closed_rows.append((opened, row))

    if not closed_rows:
        raise PaperMarketDataError("no_closed_candle_available")
    opened, row = max(closed_rows, key=lambda item: item[0])
    closed_at = opened + timedelta(seconds=interval)
    if current - closed_at > timedelta(seconds=interval * max_stale_intervals):
        raise PaperMarketDataError("paper_market_data_stale")

    values = {
        name: _decimal_string(row[name], name, positive=(name != "volume"))
        for name in ("open", "high", "low", "close", "volume")
    }
    high, low = Decimal(values["high"]), Decimal(values["low"])
    open_price, close_price = Decimal(values["open"]), Decimal(values["close"])
    if high < low or high < open_price or high < close_price or low > open_price or low > close_price:
        raise PaperMarketDataError("invalid_candle_ohlc")
    if Decimal(values["volume"]) < 0:
        raise PaperMarketDataError("invalid_candle_volume")

    return ClosedMarketCandle(
        symbol=market,
        timeframe=canonical_timeframe,
        source="nobitex",
        opened_at=opened,
        closed_at=closed_at,
        **values,
    )
