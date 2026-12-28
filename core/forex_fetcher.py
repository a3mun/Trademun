"""
core/forex_fetcher.py
OHLCV فارکس/کالا/شاخص از Biquote — نسخه ۲.۰
============================================================
🔴 تغییرات نسخه ۲.۰:
  • ۱۱ نماد (طلا، نقره، نفت، شاخص‌ها، یورو، بیت‌کوین)
  • نگه‌داری کندل OHLC معتبر حتی با حجم صفر/ناموجود؛ حذف کندل باز بر اساس زمان
  • User-Agent از TraderBot (طبق مستندات)
"""

import logging
import threading
from typing import Optional

import pandas as pd
from core.utils import parse_number
from core.data_diagnostics import record_data_diagnostic

from core.tz import ensure_utc_index
from core.forex_symbols import get_global_symbol_map

try:
    from biquote import Biquote
except ImportError:
    Biquote = None

logger = logging.getLogger(__name__)

_biquote_local = threading.local()


def _get_biquote_client():
    cached = getattr(_biquote_local, "entry", None)
    if cached is None or cached[0] is not Biquote:
        client = Biquote()
        _biquote_local.entry = (Biquote, client)
        return client
    return cached[1]


def _reset_biquote_client() -> None:
    if hasattr(_biquote_local, "entry"):
        delattr(_biquote_local, "entry")

# 🔴 نقشه‌ی TF (نام فارسی → interval Biquote)
_TF_TO_BIQUOTE = {
    "۱ دقیقه": "1m",
    "۵ دقیقه": "5m",
    "۱۵ دقیقه": "15m",
    "۳۰ دقیقه": "30m",
    "۱ ساعت": "1h",
    "روزانه": "1d",
}

def _to_biquote(ticker: str) -> Optional[str]:
    """نماد استاندارد را با نگاشت واحد بازار جهانی به Biquote تبدیل می‌کند."""
    return get_global_symbol_map().get((ticker or "").upper())


def get_forex_symbols() -> dict:
    """نگاشت ticker استاندارد به نماد واقعی Biquote."""
    return get_global_symbol_map()


def fetch_forex_candles(
    ticker: str,
    tf_name: str = "۱ ساعت",
    limit: int = 500,
) -> Optional[pd.DataFrame]:
    """دریافت کندل‌های کامل Biquote؛ حجم صفر به معنی کندل نامعتبر نیست."""
    if Biquote is None:
        record_data_diagnostic("forex", "provider_unavailable", ticker=ticker, timeframe=tf_name)
        logger.warning("[Forex] provider_unavailable ticker=%s reason=biquote_not_installed", ticker)
        return None

    symbol = _to_biquote(ticker)
    if not symbol:
        record_data_diagnostic("forex", "unsupported_symbol", ticker=ticker, timeframe=tf_name)
        logger.warning("[Forex] symbol_unsupported ticker=%s", ticker)
        return None

    interval = _TF_TO_BIQUOTE.get(tf_name)
    interval_seconds = {
        "۱ دقیقه": 60, "۵ دقیقه": 300, "۱۵ دقیقه": 900,
        "۳۰ دقیقه": 1800, "۱ ساعت": 3600, "روزانه": 86400,
    }.get(tf_name)
    if not interval or not interval_seconds:
        record_data_diagnostic("forex", "unsupported_timeframe", ticker=ticker, timeframe=tf_name)
        logger.warning("[Forex] timeframe_unsupported ticker=%s timeframe=%s", ticker, tf_name)
        return None

    try:
        bars = _get_biquote_client().ohlc(symbol, interval=interval, limit=limit)
    except Exception:
        _reset_biquote_client()
        record_data_diagnostic("forex", "provider_request_failed", ticker=ticker, timeframe=tf_name)
        logger.exception("[Forex] provider_request_failed ticker=%s timeframe=%s provider=biquote", ticker, tf_name)
        return None

    if not bars:
        record_data_diagnostic("forex", "no_candles", ticker=ticker, timeframe=tf_name, received=0)
        logger.warning("[Forex] no_candles ticker=%s timeframe=%s received=0", ticker, tf_name)
        return None

    received = len(bars)
    try:
        df = pd.DataFrame(bars)
        if "openTime" not in df.columns:
            record_data_diagnostic("forex", "invalid_payload", ticker=ticker, timeframe=tf_name, missing="openTime")
            logger.error("[Forex] invalid_payload ticker=%s missing=openTime received=%s", ticker, received)
            return None

        volume_source = "volume"
        if "volume" not in df.columns and "tickVolume" in df.columns:
            df["volume"] = df["tickVolume"]
            volume_source = "tickVolume"
        elif "volume" in df.columns and "tickVolume" in df.columns:
            volume_values = pd.to_numeric(df["volume"], errors="coerce")
            tick_values = pd.to_numeric(df["tickVolume"], errors="coerce")
            if volume_values.fillna(0).sum() == 0 and tick_values.fillna(0).sum() > 0:
                df["volume"] = df["tickVolume"]
                volume_source = "tickVolume"
        elif "volume" not in df.columns:
            df["volume"] = 0
            volume_source = "unavailable"

        raw_time = df["openTime"]
        numeric_time = pd.to_numeric(raw_time, errors="coerce")
        if numeric_time.notna().all():
            median_time = float(numeric_time.abs().median())
            time_unit = "ms" if median_time >= 100_000_000_000 else "s"
            df["time"] = pd.to_datetime(numeric_time, unit=time_unit, utc=True, errors="coerce")
        else:
            df["time"] = pd.to_datetime(raw_time, utc=True, errors="coerce")
        df.set_index("time", inplace=True)

        required = ["open", "high", "low", "close", "volume"]
        missing = [column for column in required if column not in df.columns]
        if missing:
            record_data_diagnostic("forex", "invalid_payload", ticker=ticker, timeframe=tf_name, missing=missing)
            logger.error("[Forex] invalid_payload ticker=%s missing=%s received=%s", ticker, ",".join(missing), received)
            return None

        for col in ("open", "high", "low", "close"):
            if pd.api.types.is_numeric_dtype(df[col]):
                df[col] = pd.to_numeric(df[col], errors="coerce")
            else:
                df[col] = df[col].apply(lambda value: parse_number(value) if value is not None else None)
        df["volume"] = pd.to_numeric(df["volume"], errors="coerce").fillna(0)

        ohlc = df[["open", "high", "low", "close"]]
        valid = (
            df.index.notna()
            & ohlc.notna().all(axis=1)
            & (ohlc > 0).all(axis=1)
            & (df["high"] >= ohlc.max(axis=1))
            & (df["low"] <= ohlc.min(axis=1))
            & (df["volume"] >= 0)
        )
        invalid_removed = int((~valid).sum())
        df = df.loc[valid, required].copy()

        before_dedupe = len(df)
        df = df[~df.index.duplicated(keep="last")].sort_index()
        duplicate_removed = before_dedupe - len(df)

        now = pd.Timestamp.now(tz="UTC")
        closed = (df.index + pd.to_timedelta(interval_seconds, unit="s")) <= now
        incomplete_removed = int((~closed).sum())
        df = df.loc[closed]
        df = ensure_utc_index(df)

        if df is not None and not df.empty:
            last_close_time = df.index[-1] + pd.to_timedelta(interval_seconds, unit="s")
            candle_age = max(0.0, (now - last_close_time).total_seconds())
            max_candle_age = max(120, interval_seconds * 2)
            if candle_age > max_candle_age:
                record_data_diagnostic(
                    "forex", "stale_candles", ticker=ticker, timeframe=tf_name,
                    last_candle=df.index[-1].isoformat(), age_seconds=candle_age,
                )
                logger.warning(
                    "[Forex] stale_candles ticker=%s timeframe=%s provider=biquote "
                    "received=%s invalid_removed=%s duplicate_removed=%s incomplete_removed=%s "
                    "retained=%s last_candle=%s age_seconds=%.1f max_age_seconds=%s",
                    ticker, tf_name, received, invalid_removed, duplicate_removed,
                    incomplete_removed, len(df), df.index[-1].isoformat(),
                    candle_age, max_candle_age,
                )
                return None

        if df is None or df.empty or len(df) < 20:
            record_data_diagnostic(
                "forex", "insufficient_candles", ticker=ticker, timeframe=tf_name,
                retained=0 if df is None else len(df),
            )
            logger.warning(
                "[Forex] insufficient_candles ticker=%s timeframe=%s provider=biquote "
                "received=%s invalid_removed=%s duplicate_removed=%s incomplete_removed=%s "
                "retained=%s volume_source=%s last_candle=%s",
                ticker, tf_name, received, invalid_removed, duplicate_removed,
                incomplete_removed, 0 if df is None else len(df), volume_source,
                None if df is None or df.empty else df.index[-1].isoformat(),
            )
            return None

        df.attrs["data_provider"] = "biquote"
        record_data_diagnostic(
            "forex", "ready", ticker=ticker, timeframe=tf_name,
            retained=len(df), last_candle=df.index[-1].isoformat(),
        )
        logger.info(
            "[Forex] candles_ready ticker=%s timeframe=%s provider=biquote "
            "received=%s invalid_removed=%s duplicate_removed=%s incomplete_removed=%s "
            "retained=%s volume_source=%s last_candle=%s",
            ticker, tf_name, received, invalid_removed, duplicate_removed,
            incomplete_removed, len(df), volume_source, df.index[-1].isoformat(),
        )
        return df
    except Exception:
        record_data_diagnostic("forex", "candle_parse_failed", ticker=ticker, timeframe=tf_name)
        logger.exception("[Forex] candle_parse_failed ticker=%s timeframe=%s provider=biquote received=%s", ticker, tf_name, received)
        return None


def fetch_forex_ticker(ticker: str) -> Optional[dict]:
    """قیمت لحظه‌ای (REST) — fallback اگه WebSocket قطع شد."""
    if Biquote is None:
        return None

    symbol = _to_biquote(ticker)
    if not symbol:
        return None

    try:
        bq = _get_biquote_client()
        tick = bq.tick(symbol)
    except Exception as e:
        _reset_biquote_client()
        logger.debug(f"[Forex] tick {ticker}: {e!r}")
        return None

    if not tick:
        return None

    try:
        price = float(tick.get("mid") or 0)
        if price <= 0:
            return None

        return {
            "ticker": ticker,
            "price": price,
            "change_pct": float(tick.get("dayDiffPercent") or 0),
            "source": "forex",
        }
    except (TypeError, ValueError):
        return None


__all__ = [
    "fetch_forex_candles",
    "fetch_forex_ticker",
    "get_forex_symbols",
]
