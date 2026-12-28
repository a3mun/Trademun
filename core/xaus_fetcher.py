"""
core/xaus_fetcher.py
منبع قیمت و کندل طلا/نقره — XAUS.com (فاز ۱۶.۴)
============================================================
🔴 قابلیت‌ها:
  • endpoint عمومی بدون API Key
  • /spot برای قیمت لحظه‌ای
  • /chart برای کندل‌های OHLC
  • وضعیت تازگی از data_state و updated_at بررسی می‌شود

🔴 محدودیت سازگاری:
  • کندل‌های طلا/نقره در /chart مربوط به قراردادهای آتی COMEX هستند، نه بازار نقدی XAU/USD.
  • بنابراین این کندل‌ها نباید به‌عنوان جایگزین کندل Biquote برای تحلیل XAU-USD استفاده شوند.
  • /spot فقط snapshot قیمت می‌دهد و جایگزین OHLC کامل نیست.
  • 4h پشتیبانی نمی‌شود.
"""

import logging
from datetime import datetime, timezone
from typing import Optional

import pandas as pd
import requests

logger = logging.getLogger(__name__)

BASE_URL = "https://xaus.com/api/v1"
TIMEOUT = 10

# ═══════════════════════════════════════════════════════════
# نقشه نماد
# ═══════════════════════════════════════════════════════════
SYMBOL_MAP = {
    "XAU-USD": "xau",  # طلا
    "XAG-USD": "xag",  # نقره
}


def is_in_xaus(ticker: str) -> bool:
    """آیا نماد در XAUS.com هست؟"""
    return ticker.upper() in SYMBOL_MAP


# ═══════════════════════════════════════════════════════════
# نقشه‌ی TF → interval
# ═══════════════════════════════════════════════════════════
_TF_TO_INTERVAL = {
    "۱ دقیقه": "1m",
    "۵ دقیقه": "5m",
    "۱۵ دقیقه": "15m",
    "۳۰ دقیقه": "30m",
    "۱ ساعت": "1h",
    "روزانه": "1d",
}


# ═══════════════════════════════════════════════════════════
# قیمت لحظه‌ای
# ═══════════════════════════════════════════════════════════
def fetch_xaus_ticker(ticker: str) -> Optional[dict]:
    """
    قیمت لحظه‌ای از XAUS.com.
    تأخیر: ~۲۰ ثانیه.
    """
    url = f"{BASE_URL}/spot"
    try:
        r = requests.get(url, timeout=TIMEOUT)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        logger.warning(f"[XAUS] spot {ticker}: {e}")
        return None

    if not isinstance(data, dict):
        return None

    try:
        xau = data.get("xau", {})
        price = xau.get("price")
        if not price or price <= 0:
            return None

        return {
            "price": float(price),
            "change_24h": 0.0,
            "high": 0.0,
            "low": 0.0,
        }
    except Exception as e:
        logger.warning(f"[XAUS] parse spot {ticker}: {e}")
        return None


# ═══════════════════════════════════════════════════════════
# کندل OHLCV
# ═══════════════════════════════════════════════════════════
def fetch_xaus_candles(
    ticker: str,
    tf_name: str = "۱ ساعت",
) -> Optional[pd.DataFrame]:
    """Fetch fresh XAUS COMEX futures candles; never treat them as spot XAU-USD."""
    symbol = SYMBOL_MAP.get((ticker or "").upper())
    if not symbol:
        logger.debug("[XAUS] symbol_unsupported ticker=%s", ticker)
        return None

    interval = _TF_TO_INTERVAL.get(tf_name)
    interval_seconds = {
        "۱ دقیقه": 60, "۵ دقیقه": 300, "۱۵ دقیقه": 900,
        "۳۰ دقیقه": 1800, "۱ ساعت": 3600, "روزانه": 86400,
    }.get(tf_name)
    if not interval or not interval_seconds:
        logger.warning("[XAUS] timeframe_unsupported ticker=%s timeframe=%s", ticker, tf_name)
        return None

    # XAUS documents the maximum range for each intraday interval.
    range_by_timeframe = {
        "۱ دقیقه": "1d",
        "۵ دقیقه": "5d",
        "۱۵ دقیقه": "5d",
        "۳۰ دقیقه": "1mo",
        "۱ ساعت": "3mo",
        "روزانه": "1y",
    }
    params = {"symbol": symbol, "range": range_by_timeframe[tf_name], "interval": interval}
    try:
        response = requests.get(f"{BASE_URL}/chart", params=params, timeout=TIMEOUT)
        response.raise_for_status()
        data = response.json()
    except Exception:
        logger.exception("[XAUS] provider_request_failed ticker=%s timeframe=%s", ticker, tf_name)
        return None

    if not isinstance(data, dict) or not isinstance(data.get("points"), list):
        logger.error("[XAUS] invalid_payload ticker=%s timeframe=%s", ticker, tf_name)
        return None

    # XAUS v1 chart responses expose both updated_at and data_state.
    state = data.get("data_state")
    updated_at_value = data.get("updated_at")
    if not isinstance(state, dict) or state.get("status") != "fresh" or not updated_at_value:
        logger.warning(
            "[XAUS] source_not_fresh ticker=%s timeframe=%s state=%s updated_at=%s",
            ticker, tf_name, state.get("status") if isinstance(state, dict) else None, updated_at_value,
        )
        return None

    try:
        updated_at = pd.Timestamp(updated_at_value)
        if updated_at.tzinfo is None:
            updated_at = updated_at.tz_localize("UTC")
        else:
            updated_at = updated_at.tz_convert("UTC")
    except (TypeError, ValueError):
        logger.warning("[XAUS] invalid_updated_at ticker=%s timeframe=%s value=%s", ticker, tf_name, updated_at_value)
        return None

    now = pd.Timestamp.now(tz="UTC")
    response_age = (now - updated_at).total_seconds()
    max_response_age = max(180, interval_seconds * 2)
    if response_age < -5 or response_age > max_response_age:
        logger.warning(
            "[XAUS] stale_response ticker=%s timeframe=%s response_age_seconds=%.1f max_age_seconds=%s",
            ticker, tf_name, response_age, max_response_age,
        )
        return None

    points = data["points"]
    received = len(points)
    if not points:
        logger.warning("[XAUS] no_candles ticker=%s timeframe=%s received=0", ticker, tf_name)
        return None

    try:
        df = pd.DataFrame(points)
        required_map = {"t": "time", "o": "open", "h": "high", "l": "low", "c": "close"}
        missing = [key for key in required_map if key not in df.columns]
        if missing:
            logger.error("[XAUS] invalid_payload ticker=%s missing=%s received=%s", ticker, ",".join(missing), received)
            return None

        df["time"] = pd.to_datetime(df["t"], unit="s", utc=True, errors="coerce")
        df.set_index("time", inplace=True)
        df.rename(columns={"o": "open", "h": "high", "l": "low", "c": "close", "v": "volume"}, inplace=True)
        if "volume" not in df.columns:
            df["volume"] = 0
        for col in ("open", "high", "low", "close"):
            df[col] = pd.to_numeric(df[col], errors="coerce")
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
        df = df.loc[valid, ["open", "high", "low", "close", "volume"]].copy()
        before_dedupe = len(df)
        df = df[~df.index.duplicated(keep="last")].sort_index()
        duplicate_removed = before_dedupe - len(df)

        closed = (df.index + pd.to_timedelta(interval_seconds, unit="s")) <= now
        incomplete_removed = int((~closed).sum())
        df = df.loc[closed]
        if df.empty:
            logger.warning("[XAUS] no_closed_candles ticker=%s timeframe=%s received=%s invalid_removed=%s", ticker, tf_name, received, invalid_removed)
            return None

        last_close_time = df.index[-1] + pd.to_timedelta(interval_seconds, unit="s")
        candle_age = max(0.0, (now - last_close_time).total_seconds())
        max_candle_age = max(120, interval_seconds * 2)
        if candle_age > max_candle_age:
            logger.warning(
                "[XAUS] stale_candles ticker=%s timeframe=%s received=%s invalid_removed=%s "
                "duplicate_removed=%s incomplete_removed=%s retained=%s last_candle=%s age_seconds=%.1f",
                ticker, tf_name, received, invalid_removed, duplicate_removed,
                incomplete_removed, len(df), df.index[-1].isoformat(), candle_age,
            )
            return None

        if len(df) < 20:
            logger.warning(
                "[XAUS] insufficient_candles ticker=%s timeframe=%s received=%s invalid_removed=%s "
                "duplicate_removed=%s incomplete_removed=%s retained=%s last_candle=%s",
                ticker, tf_name, received, invalid_removed, duplicate_removed,
                incomplete_removed, len(df), df.index[-1].isoformat(),
            )
            return None

        deltas = df.index.to_series().diff().dropna().dt.total_seconds()
        if not deltas.empty and float(deltas.median()) != float(interval_seconds):
            logger.warning(
                "[XAUS] timeframe_mismatch ticker=%s timeframe=%s expected_seconds=%s median_seconds=%s",
                ticker, tf_name, interval_seconds, float(deltas.median()),
            )
            return None

        df.attrs["data_provider"] = "xaus_comex_futures"
        logger.info(
            "[XAUS] candles_ready ticker=%s timeframe=%s received=%s invalid_removed=%s "
            "duplicate_removed=%s incomplete_removed=%s retained=%s last_candle=%s "
            "candle_age_seconds=%.1f response_age_seconds=%.1f",
            ticker, tf_name, received, invalid_removed, duplicate_removed,
            incomplete_removed, len(df), df.index[-1].isoformat(), candle_age, response_age,
        )
        return df
    except Exception:
        logger.exception("[XAUS] candle_parse_failed ticker=%s timeframe=%s received=%s", ticker, tf_name, received)
        return None


# ═══════════════════════════════════════════════════════════
# exports
# ═══════════════════════════════════════════════════════════
__all__ = [
    "fetch_xaus_candles",
    "fetch_xaus_ticker",
    "is_in_xaus",
]
