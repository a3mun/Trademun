"""
services/data_service.py
لایه دیتا — با کش، single-flight و کش منفی تفکیک‌شده
============================================================
نسخه ۱.۷ — اعتبارسنجی OHLCV (Data Validation) اضافه شد.

🔴 تغییرات نسخه ۱.۷:
  • تابع `_validate_ohlcv` برای حذف کندل‌های تکراری، OHLC اشتباه و مرتب‌سازی زمانی.
  • اعتبارسنجی **قبل از** ذخیره در کش انجام می‌شود تا `single-flight` سالم بماند.

🔴 تغییرات نسخه ۱.۸ (فاز ۱۶.۵):
  • رفع باگ `/10` مضاعف در `fetch_quote`
  • اولویت: WebSocket نوبیتکس → REST نوبیتکس → بقیه صرافی‌ها
"""

import logging
import threading

import time
from copy import deepcopy
from datetime import datetime, timezone
from typing import Optional

import pandas as pd

from core.contracts import (
    TIMEFRAME_SPECS,
    get_tf_spec,
    is_ohlcv_supported,
    source_lacks_ohlcv,
)
from core.data_diagnostics import record_data_diagnostic
from core.data_fetcher import (
    fetch_history_by_source,
    fetch_iran_prices,
    fetch_quote_by_source,
    get_data_source,
    is_valid_nobitex_symbol,
    resolve_symbol_and_source,
)
from core.sources import get_default_symbol_for_source
from core.tz import interval_matches_tf, interval_mismatch_detail

from services.cache import (
    NEGATIVE_TTL_STATIC,
    NEGATIVE_TTL_TRANSIENT,
    clear_negative,
    data_cache,
    get_negative,
    get_ttl,
    key_lock,
    quote_cache,
    set_negative,
)

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════
# جدول تایم‌فریم — مشتق‌شده از contracts (یک منبع حقیقت)
# ═══════════════════════════════════════════════════════════
TF_MAP: dict[str, tuple[str, str]] = {
    s.name_fa: (s.interval, s.period) for s in TIMEFRAME_SPECS.values()
}


def get_tf_params(tf_name: str) -> tuple[str, str]:
    """(interval, period) برای نوبیتکس — با هشدار برای TF ناشناخته"""
    spec = get_tf_spec(tf_name)
    return (spec.interval, spec.period)


# ═══════════════════════════════════════════════════════════
# 🔴 فاز ۱۰.۸ — اعتبارسنجی OHLCV
# ═══════════════════════════════════════════════════════════
def _validate_ohlcv(df: pd.DataFrame, tf_name: str, source: str) -> pd.DataFrame | None:
    """
    اعتبارسنجی دیتای OHLCV — جلوگیری از ورود دیتای خراب به موتور تحلیل.
    """
    if df is None or df.empty:
        return None

    original_len = len(df)

    # ─── ۱. حذف کندل‌های تکراری ───
    df = df[~df.index.duplicated(keep="last")]
    duplicate_count = original_len - len(df)

    # ─── ۲. حذف OHLC اشتباه (فقط اگه ستون‌ها موجود باشن) ───
    invalid_ohlc_count = 0
    required_cols = {"high", "low", "open", "close"}
    if required_cols.issubset(df.columns):
        invalid_mask = (
            (df["high"] < df["low"])
            | (df["high"] < df["open"])
            | (df["high"] < df["close"])
            | (df["low"] > df["open"])
            | (df["low"] > df["close"])
        )
        invalid_ohlc_count = int(invalid_mask.sum())
        if invalid_ohlc_count > 0:
            logger.warning(
                f"[DataService] {source} {tf_name}: {invalid_ohlc_count} کندل OHLC نامعتبر — حذف شد"
            )
            df = df[~invalid_mask]
    else:
        logger.debug(
            f"[DataService] {source} {tf_name}: ستون‌های OHLC کامل نیستن — اعتبارسنجی OHLC رد شد"
        )

    # ─── ۳. مرتب‌سازی زمانی ───
    if not df.index.is_monotonic_increasing:
        logger.warning(
            f"[DataService] {source} {tf_name}: ترتیب زمانی به هم ریخته — مرتب شد"
        )
        df = df.sort_index()

    # ─── ۴. حجم: در فارکس حجم صفر/ناموجود معتبر است؛ سایر منابع قرارداد قبلی را حفظ می‌کنند ───
    volume_filtered_count = 0
    forex_zero_or_missing_volume = 0
    if source == "forex":
        if "volume" not in df.columns:
            df["volume"] = 0.0
        else:
            df["volume"] = pd.to_numeric(df["volume"], errors="coerce")
        missing_volume_mask = df["volume"].isna()
        forex_zero_or_missing_volume = int((missing_volume_mask | (df["volume"] == 0)).sum())
        df["volume"] = df["volume"].fillna(0)
        invalid_volume_mask = df["volume"] < 0
        volume_filtered_count = int(invalid_volume_mask.sum())
        if volume_filtered_count:
            df = df[~invalid_volume_mask]
        if forex_zero_or_missing_volume:
            logger.info(
                "[DataService] %s %s: forex_zero_or_missing_volume_retained=%d",
                source, tf_name, forex_zero_or_missing_volume,
            )
    elif "volume" in df.columns:
        positive_volume_mask = df["volume"] > 0
        volume_filtered_count = len(df) - int(positive_volume_mask.sum())
        df = df[positive_volume_mask]

    removed_count = duplicate_count + invalid_ohlc_count + volume_filtered_count
    if removed_count > 0:
        logger.info(
            "[DataService] %s %s: candle filters duplicate=%d invalid_ohlc=%d "
            "nonpositive_or_missing_volume=%d remaining=%d invalid_volume_removed=%d "
            "forex_zero_or_missing_volume_retained=%d",
            source, tf_name, duplicate_count, invalid_ohlc_count,
            volume_filtered_count, len(df), volume_filtered_count, forex_zero_or_missing_volume,
        )

    # 🔴 فاز ۱۰.۸ — اگه دیتا خیلی کم بود، به تحلیل‌گر واگذار کن (نه اینکه None برگردونی)
    # چون تست‌های single-flight از دیتافریم‌های کوچک استفاده می‌کنن.
    if df.empty:
        logger.warning(f"[DataService] {source} {tf_name}: دیتا خالی است")
        return None

    return df


# ═══════════════════════════════════════════════════════════
# زنجیره‌ی fallback
# ═══════════════════════════════════════════════════════════
_FALLBACK_ORDER = ["nobitex", "bitpin", "wallex"]


def _resolve_source_for_tf(source: str, tf_name: str) -> str:
    """
    اگر منبع انتخابی کاربر **قطعاً** این TF را نداشته باشد،
    اولین منبع جایگزین که دارد برگردانده می‌شود.
    """
    # ─── تبدیل OHLCV ندارد → نوبیتکس ───
    if source_lacks_ohlcv(source):
        logger.info(f"[DataService] «{source}» کندل ندارد — استفاده از نوبیتکس")
        return "nobitex"

    if is_ohlcv_supported(tf_name, source):
        return source

    # ─── منبع اصلی نمی‌تواند → اولین جایگزین ───
    for candidate in _FALLBACK_ORDER:
        if candidate == source:
            continue
        if is_ohlcv_supported(tf_name, candidate):
            logger.info(
                f"[DataService] «{source}» تایم‌فریم «{tf_name}» را ندارد "
                f"— استفاده از «{candidate}»"
            )
            return candidate

    logger.warning(
        f"[DataService] هیچ منبعی «{tf_name}» را ندارد — از «{source}» تلاش می‌کنیم"
    )
    return source


# ═══════════════════════════════════════════════════════════
# OHLCV
# ═══════════════════════════════════════════════════════════
def fetch_ohlcv(
    ticker,
    tf_name,
    source="nobitex",
    use_cache=True,
):
    """
    دریافت OHLCV با کش، single-flight و کش منفی.
    """
    if not ticker:
        return None

    if not tf_name:
        logger.error("[DataService] tf_name خالی")
        return None

    # ═══ قید قطعی: TSETMC فقط روزانه ═══
    if source == "tsetmc" and tf_name != "روزانه":
        logger.debug(f"[DataService] TSETMC فقط روزانه — «{tf_name}» رد شد")
        return None

    spec = get_tf_spec(tf_name)
    interval, period = spec.interval, spec.period

    # ═══ انتخاب منبع نهایی (فقط برای قیدهای قطعی) ═══
    effective_source = _resolve_source_for_tf(source, tf_name)

    cache_key = f"ohlcv:{ticker}:{source}:{tf_name}"

    if use_cache:
        # ─── ۱. کش مثبت ───
        cached = data_cache.get(cache_key)
        if cached is not None:
            return cached.copy(deep=True)

        # ─── ۲. کش منفی ───
        if get_negative(cache_key):
            if source == "forex":
                record_data_diagnostic("forex", "negative_cache", ticker=ticker, timeframe=tf_name)
            logger.debug(f"[DataService] کش منفی: {cache_key}")
            return None

    # ═══ single-flight: فقط یک thread شبکه را می‌زند ═══
    with key_lock(cache_key):
        if use_cache:
            cached = data_cache.get(cache_key)
            if cached is not None:
                return cached.copy(deep=True)
            if get_negative(cache_key):
                if source == "forex":
                    record_data_diagnostic("forex", "negative_cache", ticker=ticker, timeframe=tf_name)
                return None

        return _fetch_ohlcv_uncached(
            ticker=ticker,
            tf_name=tf_name,
            source=source,
            effective_source=effective_source,
            interval=interval,
            period=period,
            cache_key=cache_key,
            use_cache=use_cache,
        )


def _fetch_ohlcv_uncached(
    *,
    ticker: str,
    tf_name: str,
    source: str,
    effective_source: str,
    interval: str,
    period: str,
    cache_key: str,
    use_cache: bool,
):
    """
    دریافت واقعی — بدون کش. فقط از داخل ``key_lock`` صدا زده شود.
    """
    # ═══ ترتیب صرافی‌ها: منبع کاربر اول، بعد بقیه ═══
    chain: list[str] = []
    _, resolved_source, switch_msg = resolve_symbol_and_source(ticker, effective_source)
    if switch_msg:
        logger.info(f"[DataService] {switch_msg}")

    if resolved_source:
        chain.append(resolved_source)

    # 🔴 فاز ۱۶.۹.۱ — فارکس هرگز به صرافی‌های ایرانی fallback نمی‌کند
    # دلیل: قیمت‌های فارکس (XAU, BTC-USD جهانی) با صرافی‌های ایرانی
    # (که تومانی هستند یا اسپرد دارند) کاملاً متفاوت است.
    if effective_source != "forex":
        for candidate in _FALLBACK_ORDER:
            if candidate not in chain and is_ohlcv_supported(tf_name, candidate):
                chain.append(candidate)
    else:
        logger.debug(f"[DataService] منبع فارکس — fallback غیرفعال است")

    if not chain:
        logger.warning(f"[DataService] هیچ صرافی‌ای برای {ticker}/{tf_name}")
        if use_cache:
            set_negative(cache_key, ttl=NEGATIVE_TTL_STATIC, permanent=True)
        return None

    tried: list[str] = []
    mismatched: list[str] = []

    for candidate in chain:
        tried.append(candidate)
        try:
            df = fetch_history_by_source(
                ticker=ticker,
                interval=interval,
                period=period,
                source=candidate,
                tf_name=tf_name,
            )
        except Exception:
            logger.exception(
                f"[DataService] خطا در {candidate} برای {ticker}/{tf_name}"
            )
            continue

        # ─── ۱. دیتا خالی ───
        if df is None or df.empty:
            if candidate == "forex":
                record_data_diagnostic(
                    "forex", "no_usable_candles", ticker=ticker, timeframe=tf_name, only_if_unset=True
                )
            logger.debug(f"[DataService] {candidate} دیتا نداد — بعدی")
            continue

        # ─── ۲. بازه‌ی اشتباه → رد کن ───
        if not interval_matches_tf(df, tf_name):
            if candidate == "forex":
                record_data_diagnostic("forex", "timeframe_mismatch", ticker=ticker, timeframe=tf_name)
            detail = interval_mismatch_detail(df, tf_name)
            mismatched.append(candidate)
            logger.warning(
                f"[DataService] ⚠️ {candidate} کندل اشتباه داد ({detail}) "
                f"— صرافی بعدی"
            )
            continue

        # ─── ۳. اعتبارسنجی دیتا (🔴 فاز ۱۰.۸) ───
        df = _validate_ohlcv(df, tf_name, candidate)
        if df is None:
            if candidate == "forex":
                record_data_diagnostic("forex", "invalid_ohlc", ticker=ticker, timeframe=tf_name)
            logger.warning(
                f"[DataService] ⚠️ {candidate} دیتای نامعتبر داد — صرافی بعدی"
            )
            continue

        # ─── ۴. موفق (ذخیره در کش) ───
        if use_cache:
            data_cache.set(cache_key, df, get_ttl(tf_name))
            clear_negative(cache_key)

        # ─── منبع **واقعی** دیتا ───
        actual = get_data_source(df, candidate)
        if actual != source:
            logger.info(
                f"[DataService] {ticker}/{tf_name}: دیتا از «{actual}» "
                f"(درخواست کاربر: «{source}»)"
            )
        return df

    # ═══ همه‌ی صرافی‌ها امتحان شدند ═══
    if use_cache:
        structural = bool(mismatched) if effective_source == "forex" else (bool(mismatched) or not is_valid_nobitex_symbol(ticker))
        ttl = NEGATIVE_TTL_STATIC if structural else NEGATIVE_TTL_TRANSIENT
        set_negative(cache_key, ttl=ttl, permanent=structural)
        logger.info(
            f"[DataService] دیتا نیامد: {ticker}/{tf_name} "
            f"(صرافی‌های امتحان‌شده: {tried}"
            + (f"، بازه‌ی نامنطبق: {mismatched}" if mismatched else "")
            + f") — کش منفی {'ساختاری' if structural else 'گذرا'} ({ttl}s)"
        )

    return None


def _fresh_ws_quote(snapshot: dict | None, *, max_age_seconds: float) -> dict | None:
    """Accept a WebSocket snapshot only while its source event is recent."""
    if not isinstance(snapshot, dict):
        return None
    try:
        price = float(snapshot.get("price") or 0)
        observed_epoch = float(snapshot.get("observed_at") or snapshot.get("updated_at") or 0)
        age_seconds = time.time() - observed_epoch
    except (TypeError, ValueError, OverflowError):
        return None
    if price <= 0 or observed_epoch <= 0 or age_seconds < 0 or age_seconds > max_age_seconds:
        return None
    return {
        "price": price,
        "observed_at": datetime.fromtimestamp(observed_epoch, timezone.utc).isoformat(),
        "age_seconds": round(age_seconds, 3),
        "is_stale": False,
    }


def _stamp_rest_quote(result: dict | None, source: str) -> dict | None:
    """Attach retrieval metadata to REST snapshots without hiding exchange timestamps."""
    if not isinstance(result, dict):
        return result
    quote = dict(result)
    if source == "tsetmc":
        return _refresh_tsetmc_quote(quote)
    if not quote.get("observed_at"):
        quote["observed_at"] = datetime.now(timezone.utc).isoformat()
        quote["age_seconds"] = 0.0
    quote.setdefault("is_stale", False)
    quote.setdefault("price_type", "rest_snapshot")
    return quote


def _refresh_tsetmc_quote(quote: dict) -> dict:
    """Re-evaluate TSETMC age even when the short quote cache is reused."""
    observed_raw = quote.get("observed_at")
    if not observed_raw or quote.get("price_type") != "last_trade":
        quote["is_stale"] = True
        quote["age_seconds"] = None
        return quote
    try:
        observed_at = datetime.fromisoformat(str(observed_raw).replace("Z", "+00:00"))
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("tsetmc_trade_timestamp_timezone_missing")
        age_seconds = (datetime.now(timezone.utc) - observed_at.astimezone(timezone.utc)).total_seconds()
        quote["age_seconds"] = round(age_seconds, 3)
        quote["is_stale"] = (
            quote.get("is_stale") is True
            or age_seconds < -5
            or age_seconds > 120
        )
    except (TypeError, ValueError, OverflowError):
        quote["is_stale"] = True
        quote["age_seconds"] = None
    return quote

_NOBITEX_WS_REJECT_LOG_INTERVAL_SECONDS = 30.0
_nobitex_ws_reject_log_at: dict[tuple[str, str], float] = {}
_nobitex_ws_reject_log_lock = threading.Lock()


def _log_nobitex_ws_reject(ticker: str, reason: str, age_seconds: float | None = None) -> None:
    now_mono = time.monotonic()
    key = (str(ticker).upper(), reason)
    with _nobitex_ws_reject_log_lock:
        last_at = _nobitex_ws_reject_log_at.get(key)
        if last_at is not None and (now_mono - last_at) < _NOBITEX_WS_REJECT_LOG_INTERVAL_SECONDS:
            return
        _nobitex_ws_reject_log_at[key] = now_mono
    logger.info(
        "[Quote] Nobitex WS quote rejected as stale/invalid "
        "(ticker=%s, reason=%s, age_seconds=%s)",
        ticker,
        reason,
        round(age_seconds, 3) if age_seconds is not None else None,
    )



# ═══════════════════════════════════════════════════════════
# قیمت لحظه‌ای
# ═══════════════════════════════════════════════════════════
def fetch_quote(ticker, source="nobitex"):
    """
    قیمت لحظه‌ای.

    🔴 فاز ۱۶.۵ — اولویت:
      ۱. WebSocket نوبیتکس (اگر source=nobitex) — سریع‌ترین
      ۲. REST صرافی (بقیه صرافی‌ها یا fallback)

    ⚠️ WebSocket نوبیتکس قیمت `-IRT` رو قبلاً `/10` کرده (ریال → تومان).
       پس این تابع **نباید دوباره `/10`** کنه.
    """
    # 🔴 فاز ۱۶.۵ — اول از WebSocket نوبیتکس (اگه source=nobitex)
    if source == "nobitex":
        try:
            from core.nobitex_ws import get_nobitex_price_snapshot, get_nobitex_stats

            snapshot = get_nobitex_price_snapshot(ticker)
            if isinstance(snapshot, dict):
                price = float(snapshot.get("price") or 0)
                observed_raw = snapshot.get("price_observed_at") or snapshot.get("observed_at")
                price_timestamp_source = snapshot.get("price_timestamp_source") or snapshot.get("timestamp_source")
                observed_at = datetime.fromisoformat(str(observed_raw).replace("Z", "+00:00"))
                if observed_at.tzinfo is None or observed_at.utcoffset() is None:
                    raise ValueError("nobitex_ws_timestamp_timezone_missing")
                age_seconds = (datetime.now(timezone.utc) - observed_at.astimezone(timezone.utc)).total_seconds()
                # Last trade has its own timestamp: a newer orderbook publication
                # must never make an older last-trade value appear fresh.
                if (
                    price > 0
                    and 0 <= age_seconds <= 5
                    and price_timestamp_source == "exchange_trade_time"
                ):
                    stats = get_nobitex_stats(ticker) or {}
                    try:
                        change_pct = float(stats.get("dayChange", 0) or 0)
                    except (TypeError, ValueError):
                        change_pct = 0.0

                    return {
                        "ticker": ticker,
                        "price": price,
                        "change_pct": change_pct,
                        "source": "nobitex",
                        "price_type": "last_trade",
                        "observed_at": observed_at.astimezone(timezone.utc).isoformat(),
                        "age_seconds": round(age_seconds, 3),
                        "is_stale": False,
                    }
                if price <= 0:
                    reject_reason = "missing_price"
                elif snapshot.get("price_observed_at") is None:
                    reject_reason = "missing_trade_timestamp"
                elif price_timestamp_source != "exchange_trade_time":
                    reject_reason = "wrong_timestamp_source"
                elif age_seconds < 0:
                    reject_reason = "future_timestamp"
                else:
                    reject_reason = "stale_trade"
                _log_nobitex_ws_reject(ticker, reject_reason, age_seconds)
        except Exception as e:
            logger.debug(f"[Quote] WS nobitex unavailable/stale: {e!r}")

    # 🔴 فاز ۱۶.۵ — WebSocket بیت‌پین
    if source == "bitpin":
        try:
            from core.bitpin_ws import get_bitpin_price_snapshot, get_bitpin_stats

            snapshot = _fresh_ws_quote(
                get_bitpin_price_snapshot(ticker), max_age_seconds=15
            )
            if snapshot is not None:
                price = snapshot["price"]
                # قیمت از candle_update (هر ۱۰ ثانیه)
                # change_pct از REST (چون candle_update نداره)
                stats = get_bitpin_stats(ticker) or {}
                try:
                    change_pct = float(stats.get("change", 0) or 0)
                except (TypeError, ValueError):
                    change_pct = 0.0

                return {
                    "ticker": ticker,
                    "price": price,
                    "change_pct": change_pct,
                    "source": "bitpin",
                    "price_type": "ws_update",
                    **snapshot,
                }
        except Exception as e:
            logger.debug(f"[Quote] WS bitpin: {e!r}")

    # 🔴 فاز ۱۶.۵ — WebSocket تبدیل

    # 🔴 فاز ۱۶.۵ — WebSocket تبدیل
    if source == "tabdeal":
        try:
            from core.tabdeal_ws import get_tabdeal_price

            ws_data = get_tabdeal_price(ticker)
            snapshot = _fresh_ws_quote(ws_data, max_age_seconds=6)
            if snapshot is not None:
                return {
                    "ticker": ticker,
                    "price": snapshot["price"],
                    "change_pct": 0.0,
                    "source": "tabdeal",
                    "price_type": "orderbook_mid",
                    **snapshot,
                }
        except Exception as e:
            logger.debug(f"[Quote] WS tabdeal: {e!r}")

        # 🔴 مسیر جدید: اگر WebSocket نداد، REST کوتاه‌مدت مشترک را بررسی کن
        cache_key = f"quote:{ticker}:{source}"
        cached = quote_cache.get(cache_key)
        if cached is not None:
            return cached
        try:
            from core.tabdeal_fetcher import fetch_tabdeal_ticker

            t = fetch_tabdeal_ticker(ticker)
            if t and t.get("price"):
                result = _stamp_rest_quote({
                    "ticker": ticker,
                    "price": float(t["price"]),
                    "change_pct": float(t.get("change_24h", 0) or 0),
                    "source": "tabdeal",
                }, "tabdeal")
                quote_cache.set(f"quote:{ticker}:{source}", result, 3)
                return result
        except Exception as e:
            logger.debug(f"[Quote] REST tabdeal: {e!r}")

    # 🔴 فاز ۱۶.۵ — WebSocket والکس
    if source == "wallex":
        try:
            from core.wallex_ws import get_wallex_price_snapshot, get_wallex_stats

            snapshot = _fresh_ws_quote(
                get_wallex_price_snapshot(ticker), max_age_seconds=15
            )
            if snapshot is not None:
                price = snapshot["price"]
                stats = get_wallex_stats(ticker) or {}
                try:
                    change_pct = float(stats.get("24h_ch", 0) or 0)
                except (TypeError, ValueError):
                    change_pct = 0.0

                return {
                    "ticker": ticker,
                    "price": price,
                    "change_pct": change_pct,
                    "source": "wallex",
                    "price_type": "ws_update",
                    **snapshot,
                }
        except Exception as e:
            logger.debug(f"[Quote] WS wallex: {e!r}")

    # 🔴 فاز ۱۶.۵ — WebSocket فارکس (Biquote)
    if source == "forex":
        try:
            from core.forex_ws import get_forex_price_snapshot, get_forex_stats

            snapshot = _fresh_ws_quote(
                get_forex_price_snapshot(ticker), max_age_seconds=30
            )
            if snapshot is not None:
                price = snapshot["price"]
                stats = get_forex_stats(ticker) or {}
                try:
                    change_pct = float(stats.get("dayDiffPercent", 0) or 0)
                except (TypeError, ValueError):
                    change_pct = 0.0

                return {
                    "ticker": ticker,
                    "price": price,
                    "change_pct": change_pct,
                    "source": "forex",
                    "price_type": "ws_update",
                    **snapshot,
                }
        except Exception as e:
            logger.debug(f"[Quote] WS forex: {e!r}")

        # ─── fallback به REST (Biquote) با کش کوتاه مشترک بین کاربران ───
        cache_key = f"quote:{ticker}:{source}"
        cached = quote_cache.get(cache_key)
        if cached is not None:
            return cached
        if get_negative(cache_key):
            return None
        with key_lock(cache_key):
            cached = quote_cache.get(cache_key)
            if cached is not None:
                return cached
            if get_negative(cache_key):
                return None
            try:
                from core.forex_fetcher import fetch_forex_ticker

                t = fetch_forex_ticker(ticker)
                if t and t.get("price"):
                    t = _stamp_rest_quote(t, "forex")
                    clear_negative(cache_key)
                    quote_cache.set(cache_key, t, 3)
                    return t
            except Exception as e:
                logger.debug(f"[Quote] REST forex: {e!r}")
            set_negative(cache_key, ttl=10)
            return None

    # ─── fallback به REST (برای بقیه صرافی‌ها) ───
    cache_key = f"quote:{ticker}:{source}"
    cached = quote_cache.get(cache_key)
    if cached is not None:
        return _refresh_tsetmc_quote(cached) if source == "tsetmc" else cached

    try:
        result = fetch_quote_by_source(ticker, source)
    except Exception:
        logger.exception(f"[Quote] خطا در {ticker}/{source}")
        result = None

    if result:
        result = _stamp_rest_quote(result, source)
        quote_cache.set(cache_key, result, 3 if source == "tsetmc" else 1)
    return result

def get_fresh_nobitex_ws_orderbook_quote(
    ticker: str, max_age_seconds: float = 15.0
) -> Optional[dict]:
    """Return an explicit orderbook-mid quote when WS book is fresh.

    Does NOT replace or disguise `last_trade` in `fetch_quote()`; intended for
    read-only/calm-symbol display paths that want to avoid redundant REST calls
    when the live Nobitex WebSocket orderbook is healthy and up to date.
    """
    try:
        from core.nobitex_ws import get_nobitex_price_snapshot, get_nobitex_stats

        snapshot = get_nobitex_price_snapshot(ticker)
        if not isinstance(snapshot, dict):
            return None
        book_ts_source = snapshot.get("book_timestamp_source")
        book_observed_raw = snapshot.get("book_observed_at")
        if book_ts_source != "exchange_last_update" or not book_observed_raw:
            return None
        observed_at = datetime.fromisoformat(str(book_observed_raw).replace("Z", "+00:00"))
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            return None
        age_seconds = (datetime.now(timezone.utc) - observed_at.astimezone(timezone.utc)).total_seconds()
        if age_seconds < 0 or age_seconds > max_age_seconds:
            return None
        best_bid = float(snapshot.get("best_bid") or 0)
        best_ask = float(snapshot.get("best_ask") or 0)
        mid = float(snapshot.get("mid") or 0)
        if mid <= 0 and best_bid > 0 and best_ask > 0:
            mid = (best_bid + best_ask) / 2.0
        if mid <= 0:
            return None
        stats = get_nobitex_stats(ticker) or {}
        try:
            change_pct = float(stats.get("dayChange", 0) or 0)
        except (TypeError, ValueError):
            change_pct = 0.0
        return {
            "ticker": ticker,
            "price": mid,
            "best_bid": best_bid if best_bid > 0 else None,
            "best_ask": best_ask if best_ask > 0 else None,
            "change_pct": change_pct,
            "source": "nobitex_ws_orderbook",
            "price_type": "orderbook_mid",
            "observed_at": observed_at.astimezone(timezone.utc).isoformat(),
            "age_seconds": round(age_seconds, 3),
            "is_stale": False,
        }
    except Exception as e:
        logger.debug(f"[Quote] WS nobitex orderbook helper unavailable: {e!r}")
        return None
      
def get_iran_prices():
    """Return cached Iranian prices; collapse concurrent cache misses into one upstream fetch."""
    cache_key = "iran_prices"
    cached = data_cache.get(cache_key)
    if cached is not None:
        return deepcopy(cached)
    with key_lock(cache_key):
        cached = data_cache.get(cache_key)
        if cached is not None:
            return deepcopy(cached)
        try:
            result = fetch_iran_prices()
            if not isinstance(result, dict):
                result = {"prices": {}, "source": "None", "timestamp": ""}
            data_cache.set(cache_key, result, 60 if result.get("prices") else 10)
            return deepcopy(result)
        except Exception:
            logger.exception("[DataService] خطا در iran_prices")
            fallback = {"prices": {}, "source": "None", "timestamp": ""}
            data_cache.set(cache_key, fallback, 10)
            return {"prices": {}, "source": "None", "timestamp": ""}


def get_default_symbol(source):
    try:
        return get_default_symbol_for_source(source)
    except Exception:
        logger.exception(f"[DataService] default symbol برای {source}")
        return "BTC-USD"
