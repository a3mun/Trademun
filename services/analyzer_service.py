"""
services/analyzer_service.py
لایه تحلیل — با کش + fingerprint + analyzer_version
============================================================
نسخه ۵.۲ · فاز ۱۶.۵.۱
🔴 تغییرات:
  • single-flight lock برای analyze_multi_tf (۱۰۰ کاربر → ۱ محاسبه)
  • single-flight lock برای analyze (prevent thundering herd)
  • بقیه دست‌نخورده
"""

import logging

from sqlalchemy.exc import SQLAlchemyError
import math
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Optional

from core.analyzer import (
    ANALYZER_VERSION,
    _build_ai_export,
    _build_fundamental_context,
    analyze_symbol,
    build_analysis_paragraph,
    build_checklist_weighted,
    compute_fear_greed,
    _confidence_tier,
    _determine_signal,
)
from core.contracts import Signal as SigEnum, TF_NAMES, get_signal_timeout
from core.strategies import get_min_confidence, get_strategy_timeout

from services.cache import (
    analysis_cache,
    get_ttl,
    make_fingerprint,
    key_lock,  # 🔴 فاز ۱۶.۵.۱ — single-flight
)
from services.data_service import fetch_ohlcv, fetch_quote
from core.data_fetcher import get_data_source

logger = logging.getLogger(__name__)


def _apply_tabdeal_signal_guard(
    output: dict,
    ticker: str,
    tf_name: str,
    market_type: str,
    risk_profile: str,
    strategy: str,
) -> dict:
    """
    Tabdeal has no independent OHLCV feed in this integration.
    Keep its own live quote/order book, but never expose a fallback-derived
    trading signal or analysis as if it belonged to Tabdeal.
    """
    if output.get("source_requested", output.get("source")) != "tabdeal":
        return output

    guarded = dict(output)
    guarded["analysis_available"] = False
    guarded["fallback_signal_available"] = False

    # Preserve requested source metadata only. The dedicated quote and
    # OrderBookPanel endpoints fetch Tabdeal's own live data independently;
    # never copy fallback candle prices or order-book data into this result.
    # Clear every field that could be interpreted as a technical analysis,
    # directional recommendation, confidence, or trade plan.
    guarded.update({
        # Tabdeal's own live quote is fetched by /analyze/quote; never
        # substitute the fallback exchange's candle close as Tabdeal price.
        "price": 0.0,
        "signal_entry_price": None,
        "close_series": [],
        "orderbook": None,
        "signal": "",
        "direction": "neutral",
        "confidence": 0,
        "confidence_tier": "neutral",
        "is_golden": False,
        "consensus": "neutral",
        "regime": "",
        "session_label": "",
        "strategy_name": "",
        "action_fa": "",
        "explanation": "",
        "sl": None,
        "tp": None,
        "rr": None,
        "tp_levels": None,
        "rr_gross": None,
        "rr_net": None,
        "fee_pct": None,
        "fee_ratio": None,
        "breakeven_pct": None,
        "is_worthwhile": None,
        "timeframe_viable": None,
        "sl_tp_scaled": False,
        "scale_factor": None,
        "scale_reason": None,
        "original_sl": None,
        "original_tp": None,
        "rr_decay_pct": None,
        "execution_cost": None,
        "sl_tp_type": None,
        "orderbook": None,
        "atr": 0.0,
        "atr_mult_sl": 1.0,
        "atr_mult_tp": 1.5,
        "support": 0.0,
        "resistance": 0.0,
        "pivots": {},
        "swings": {},
        "fibonacci": {},
        "groups": {},
        "votes_long": 0,
        "votes_short": 0,
        "votes_neutral": 0,
        "reasons": [],
        "scenarios": [],
        "traps": {},
        "traps_summary": {},
        "divergence": {},
        "multi_tf_info": "",
        "multi_tf_ok": False,
        "neutral_explain": {},
        "deep_analysis": "",
        "checklist": {},
        "ai_export": "",
        "fundamental_lines": [],
        "pre_breakout": {},
        "pre_breakout_score": 0,
        "is_pre_breakout": False,
        "pump_score": 0,
        "dump_score": 0,
        "pump_warning": "none",
        "pump_type": "none",
        "suggested_entry": None,
        "suggested_entry_method": None,
        "suggested_entry_distance_pct": None,
    })
    return guarded


_ORDERBOOK_ENABLED = True


def _orderbook_enabled() -> bool:
    return _ORDERBOOK_ENABLED


def set_orderbook_enabled(enabled: bool) -> None:
    global _ORDERBOOK_ENABLED
    _ORDERBOOK_ENABLED = bool(enabled)


def _is_iranian(ticker: str) -> bool:
    if not ticker:
        return False
    upper = ticker.upper()
    if upper.endswith("-IRT") or upper.endswith("-RLS"):
        return True
    return not ticker[0].isascii()


def _has_fresh_tsetmc_trade(live: Optional[dict]) -> bool:
    """Only inject an actual, recent TSETMC trade into analysis/live-price fields."""
    return (
        isinstance(live, dict)
        and bool(live.get("price"))
        and live.get("is_stale") is not True
        and live.get("price_type", "last_trade") == "last_trade"
    )


def _resolve_live_price(ticker: str, source: str, fallback: float) -> float:
    is_iranian_stock = bool(ticker) and not ticker[0].isascii()
    if not (source == "tsetmc" or is_iranian_stock):
        return float(fallback or 0.0)
    try:
        from core.tsetmc_fetcher import fetch_tsetmc_live_quote

        live = fetch_tsetmc_live_quote(ticker)
        if _has_fresh_tsetmc_trade(live):
            return float(live["price"])
    except Exception:
        pass
    return float(fallback or 0.0)


def _make_cache_key(
    ticker: str,
    source: str,
    tf_name: str,
    market_type: str,
    risk_profile: str,
    strategy: str = "swing",
) -> str:
    """
    🔴 فاز ۱۴.۷.۲ — cache key بدون include_extras
    (چون analyze_multi_tf هم include_extras=True شد → cache مشترک)
    """
    return f"analysis:v{ANALYZER_VERSION}:{ticker}:{source}:{tf_name}:{market_type}:{risk_profile}:{strategy}"


def _make_versioned_fingerprint(df, tf_name: str) -> str:
    raw_fp = make_fingerprint(df, tf_name)
    return f"v{ANALYZER_VERSION}:{raw_fp}"


def _compute_timeout_planned_min(
    result: dict,
    tf_name: str,
    market_type: str,
    strategy: Optional[str] = None,
) -> int:
    """
    محاسبه timeout بر اساس فاصله TP؛ سقف Swing سی‌دقیقه/یک‌ساعته ۱۰ کندل است.
    """
    tf_minutes = {
        "۱ دقیقه": 1,
        "۵ دقیقه": 5,
        "۱۵ دقیقه": 15,
        "۳۰ دقیقه": 30,
        "۱ ساعت": 60,
        "روزانه": 1440,
    }.get(tf_name, 5)

    fallback_td = get_signal_timeout(tf_name, market_type)
    fallback_min = int(fallback_td.total_seconds() / 60)
    if (
        str(strategy or "").strip().lower() == "swing"
        and tf_name in {"۳۰ دقیقه", "۱ ساعت"}
    ):
        fallback_min = min(fallback_min, get_strategy_timeout("swing", tf_name))

    try:
        price = float(result.get("signal_entry_price") or result.get("price") or 0)
        atr = float(result.get("atr") or 0)
        sl_tp = result.get("sl_tp") or {}
        tp = float(sl_tp.get("tp") or result.get("tp") or 0)

        if price <= 0 or atr <= 0 or tp <= 0:
            return fallback_min

        avg_candle_pct = (atr / price) * 100
        tp_distance_pct = abs(tp - price) / price * 100

        if avg_candle_pct <= 0 or tp_distance_pct <= 0:
            return fallback_min

        candles_needed = math.ceil(tp_distance_pct / avg_candle_pct)
        timeout_candles = candles_needed * 1.5
        timeout_candles = max(3, min(60, timeout_candles))
        timeout_min = int(timeout_candles * tf_minutes)
        if (
            str(strategy or "").strip().lower() == "swing"
            and tf_name in {"۳۰ دقیقه", "۱ ساعت"}
        ):
            timeout_min = min(timeout_min, get_strategy_timeout("swing", tf_name))

        logger.debug(
            f"[Timeout] {result.get('ticker', '?')} {tf_name}: "
            f"TP={tp_distance_pct:.2f}% ATR={avg_candle_pct:.2f}% "
            f"→ candles={candles_needed} → {timeout_min}min "
            f"(fallback was {fallback_min}min)"
        )
        return timeout_min
    except Exception as e:
        logger.warning(f"[Timeout] compute failed: {e!r} — using fallback")
        return fallback_min


def _refresh_live_fields(
    cached: dict,
    df,
    live_quote: Optional[dict] = None,
    live_quote_checked: bool = False,
    include_extras: bool = True,
) -> dict:
    try:
        if df is None or df.empty:
            return cached

        ticker_for_quote = cached.get("ticker", "")
        source_for_quote = cached.get("source_used") or cached.get("source", "")
        if source_for_quote == "tsetmc" or (
            ticker_for_quote and not ticker_for_quote[0].isascii()
        ):
            try:
                if live_quote_checked:
                    live = live_quote
                else:
                    from core.tsetmc_fetcher import fetch_tsetmc_live_quote

                    live = fetch_tsetmc_live_quote(ticker_for_quote)
                if _has_fresh_tsetmc_trade(live):
                    fresh_price = float(live["price"])
                else:
                    fresh_price = float(df["close"].iloc[-1])
            except Exception:
                fresh_price = float(df["close"].iloc[-1])
        else:
            fresh_price = float(df["close"].iloc[-1])
    except Exception:
        return cached

    out = dict(cached)
    out["price"] = fresh_price

    try:
        out["close_series"] = [float(x) for x in df["close"].tail(30).tolist()]
    except Exception as e:
        logger.warning(f"[Analyzer] _refresh: {e!r}")

    if include_extras:
        try:
            from core.contracts import get_fee_rate as _gfr

            _fee = cached.get("fee_pct")
            if _fee is None:
                _mt = cached.get("market_type", "spot")
                _fee = (
                    _gfr(
                        cached.get("source_used") or cached.get("source") or "nobitex",
                        market_type=_mt,
                        ticker=cached.get("ticker", ""),
                    )
                    * 100
                )
            out["fundamental_lines"] = _build_fundamental_context(
                df=df,
                r_main=cached,
                ticker=cached.get("ticker", ""),
                is_iranian=_is_iranian(cached.get("ticker", "")),
                unit="تومان",
                fee_pct=_fee,
            )
        except Exception as e:
            logger.warning("[Analyzer] _refresh fundamental: %s", type(e).__name__)

        try:
            out["ai_export"] = _build_ai_export(
                ticker=cached.get("ticker", ""),
                name=cached.get("name", ""),
                tf_name=cached.get("timeframe", "۵ دقیقه"),
                analysis=out,
                tfs_data=None,
                df=df,
            )
        except Exception as e:
            logger.warning("[Analyzer] _refresh ai_export: %s", type(e).__name__)
    return out


def _fear_greed_label(value: float) -> tuple[str, str, str]:
    if value <= 20:
        return ("ترس شدید", "red", "😱")
    elif value <= 40:
        return ("ترس", "red", "😰")
    elif value <= 60:
        return ("خنثی", "yellow", "😐")
    elif value <= 80:
        return ("طمع", "green", "🤑")
    else:
        return ("طمع شدید", "green", "🚀")


def _record_signal_safe(
    ticker: str,
    ticker_name: str,
    tf_name: str,
    source: str,
    market_type: str,
    risk_profile: str,
    strategy: str,
    output: dict,
    skip_record: bool,
) -> None:
    if skip_record or source == "tabdeal":
        return
    if output.get("is_fallback"):
        return

    try:
        from services.signal_recorder import record_signal

        _is_irt = bool(ticker) and (
            "-IRT" in ticker.upper()
            or "-RLS" in ticker.upper()
            or (ticker and not ticker[0].isascii())
        )

        timeout_planned_min = _compute_timeout_planned_min(
            result=output,
            tf_name=tf_name,
            market_type=market_type,
            strategy=strategy,
        )

        execution_cost_metadata = output.get("execution_cost")
        execution_cost_metadata = (
            dict(execution_cost_metadata)
            if isinstance(execution_cost_metadata, dict)
            else {}
        )
        execution_cost_metadata["entry_price_basis"] = "analysis_reference"

        record_signal(
            ticker=ticker,
            name=ticker_name or ticker,
            signal=output.get("signal", ""),
            price=(
                output.get("signal_entry_price")
                if output.get("signal_entry_price") is not None
                else output.get("price", 0)
            ),
            tf_name=tf_name,
            source=source,
            market_type=market_type,
            risk_profile=risk_profile,
            strategy=strategy,
            sl_tp={
                "sl": output.get("sl"),
                "tp": output.get("tp"),
                "type": output.get("direction"),
            },
            direction=output.get("direction", "neutral"),
            confidence=output.get("confidence", 0),
            consensus=output.get("consensus", "neutral"),
            regime=output.get("regime", "range"),
            rr=output.get("rr"),
            traps=output.get("traps", {}),
            rr_net=output.get("rr_net"),
            fee_pct=output.get("fee_pct"),
            fee_ratio=output.get("fee_ratio"),
            breakeven_pct=output.get("breakeven_pct"),
            is_worthwhile=output.get("is_worthwhile"),
            timeframe_viable=output.get("timeframe_viable"),
            rr_decay_pct=output.get("rr_decay_pct"),
            execution_cost=execution_cost_metadata,
            orderbook_available=bool(output.get("orderbook")),
            trade_side_irt=_is_irt,
            trend_predicted_at_entry=output.get("trend_predicted_at_entry", "flat"),
            pump_score=output.get("pump_score"),
            dump_score=output.get("dump_score"),
            pump_warning=output.get("pump_warning"),
            pump_type=output.get("pump_type"),
            suggested_entry=output.get("suggested_entry"),
            suggested_entry_method=output.get("suggested_entry_method"),
            suggested_entry_distance_pct=output.get("suggested_entry_distance_pct"),
            tp_levels=output.get("tp_levels"),
            timeout_planned_min=timeout_planned_min,
        )
    except Exception as e:
        logger.debug(f"[Analyzer] record_signal: {e}")


def analyze(
    ticker: str,
    source: str = "nobitex",
    tf_name: str = "۵ دقیقه",
    market_type: str = "futures",
    risk_profile: str = "aggressive",
    ticker_name: str = "",
    include_extras: bool = True,
    use_cache: bool = True,
    skip_record: bool = False,
    strategy: str = "swing",
) -> Optional[dict]:

    if not ticker:
        return None

    from core.contracts import is_active_source, is_planned_source

    if not is_active_source(source) and not is_planned_source(source):
        return None

    from core.contracts import is_source_analysis_tf_supported
    if not is_source_analysis_tf_supported(tf_name, source):
        return None

    is_iranian_stock = not ticker[0].isascii()
    if is_iranian_stock:
        if tf_name != "روزانه":
            return None
        source = "tsetmc"

    # 🔴 فاز ۱۶.۵.۱ — single-flight lock
    # جلوگیری از محاسبه‌ی تکراری وقتی چند کاربر هم‌زمان cache miss می‌خورن
    cache_key = _make_cache_key(
        ticker, source, tf_name, market_type, risk_profile, strategy
    )

    with key_lock(cache_key):
        return _analyze_impl(
            ticker=ticker,
            source=source,
            tf_name=tf_name,
            market_type=market_type,
            risk_profile=risk_profile,
            ticker_name=ticker_name,
            include_extras=include_extras,
            use_cache=use_cache,
            skip_record=skip_record,
            strategy=strategy,
            is_iranian_stock=is_iranian_stock,
        )


def _analyze_impl(
    ticker: str,
    source: str,
    tf_name: str,
    market_type: str,
    risk_profile: str,
    ticker_name: str,
    include_extras: bool,
    use_cache: bool,
    skip_record: bool,
    strategy: str,
    is_iranian_stock: bool,
) -> Optional[dict]:
    """
    پیاده‌سازی واقعی analyze — بعد از گرفتن lock.
    این تابع فقط از طریق analyze() صدا زده می‌شه.
    """
    df = fetch_ohlcv(ticker, tf_name, source, use_cache=use_cache)
    if df is None or df.empty:
        return None

    live_quote = None
    live_quote_checked = False
    if source == "tsetmc" or is_iranian_stock:
        live_quote_checked = True
        try:
            from core.tsetmc_fetcher import fetch_tsetmc_live_quote

            live_quote = fetch_tsetmc_live_quote(ticker)
            if _has_fresh_tsetmc_trade(live_quote):
                live_price = float(live_quote["price"])
                if not df.empty:
                    df.iloc[-1, df.columns.get_loc("close")] = live_price
                    df.iloc[-1, df.columns.get_loc("high")] = max(
                        float(df.iloc[-1]["high"]), live_price
                    )
                    df.iloc[-1, df.columns.get_loc("low")] = min(
                        float(df.iloc[-1]["low"]), live_price
                    )
        except Exception as e:
            logger.warning(f"[Analyzer] live price update failed: {e!r}")

    data_source = get_data_source(df, source)
    fingerprint = _make_versioned_fingerprint(df, tf_name) if use_cache else ""
    cache_key = _make_cache_key(
        ticker, source, tf_name, market_type, risk_profile, strategy
    ) + f":extras:{int(bool(include_extras))}"
    fp_key = f"{cache_key}:fp"

    if use_cache:
        # 🔴 فاز ۱۶.۵ — کش هوشمند:
        # برای TFهای پایین (۱، ۵، ۱۵ دقیقه): fingerprint باید یکسان باشه
        # برای TFهای بالا (۳۰ دقیقه، ۱ ساعت، روزانه): فقط TTL کافیه
        TF_STRICT_FP = {"۱ دقیقه", "۵ دقیقه", "۱۵ دقیقه"}

        cached_result = analysis_cache.get(cache_key)
        if cached_result is not None:
            if tf_name in TF_STRICT_FP:
                cached_fp = analysis_cache.get(fp_key)
                if cached_fp != fingerprint:
                    cached_result = None  # fingerprint عوض شده → کش باطل

        if cached_result is not None:
            out = _refresh_live_fields(
                cached_result,
                df,
                live_quote=live_quote,
                live_quote_checked=live_quote_checked,
                include_extras=include_extras,
            )
            out["source_used"] = data_source
            out["is_fallback"] = data_source != source
            out.pop("orderbook", None)

            if not skip_record and tf_name != "۱ دقیقه":
                _record_signal_safe(
                    ticker,
                    ticker_name,
                    tf_name,
                    source,
                    market_type,
                    risk_profile,
                    strategy,
                    out,
                    skip_record,
                )
            guarded = _apply_tabdeal_signal_guard(
                out, ticker, tf_name, market_type, risk_profile, strategy
            )
            if source == "tabdeal":
                # Replace any legacy raw cached analysis with the sanitized response.
                analysis_cache.set(cache_key, guarded, get_ttl(tf_name))
            return guarded

    orderbook = None
    if include_extras and _orderbook_enabled():
        try:
            from core.orderbook import get_orderbook

            orderbook = get_orderbook(ticker, data_source, depth=20)
        except Exception:
            pass

    try:
        result = analyze_symbol(
            df=df,
            risk_profile=risk_profile,
            tf_name=tf_name,
            tfs_data=None,
            market_type=market_type,
            ticker=ticker,
            source=data_source,
            orderbook=orderbook,
            strategy=strategy,
        )
    except Exception as e:
        logger.error(f"[Analyzer] خطا در analyze_symbol: {e}")
        return None

    if result is None:
        return None

    sl_tp = result.get("sl_tp") or {}

    if include_extras:
        try:
            from core.contracts import get_fee_rate as _gfr

            effective_fee_pct = sl_tp.get("fee_pct")
            if effective_fee_pct is None:
                effective_fee_pct = (
                    _gfr(
                        data_source or "nobitex", market_type=market_type, ticker=ticker
                    )
                    * 100
                )
            result["fundamental_lines"] = _build_fundamental_context(
                df=df,
                r_main=result,
                ticker=ticker,
                is_iranian=_is_iranian(ticker),
                unit="تومان",
                fee_pct=effective_fee_pct,
            )
        except Exception:
            pass

    output = {
        "ok": True,
        "ticker": ticker,
        "name": ticker_name or ticker,
        "source": source,
        "source_requested": source,
        "source_used": data_source,
        "is_fallback": data_source != source,
        "timeframe": tf_name,
        "market_type": market_type,
        "risk_profile": risk_profile,
        "strategy": strategy,
        # SL/TP and R:R are calculated from result["price"]. Keep that
        # reference separate from the refreshed live display quote so signal
        # history never records a different entry basis than its trade plan.
        "signal_entry_price": result.get("price"),
        "price": _resolve_live_price(ticker, data_source, result.get("price", 0.0)),
        "signal": result.get("signal", "خنثی"),
        "direction": result.get("direction", "neutral"),
        "confidence": result.get("confidence", 0),
        "trade_quality_score": result.get("trade_quality_score", result.get("confidence", 0)),
        "trade_quality_score_base": result.get("trade_quality_score_base", result.get("trade_quality_score", result.get("confidence", 0))),
        "score": result.get("score"),
        "raw_score": result.get("raw_score"),
        "adx": result.get("adx"),
        "confidence_tier": result.get("confidence_tier", "neutral"),
        "is_golden": result.get("is_golden", False),
        "consensus": result.get("consensus", "neutral"),
        "regime": result.get("regime", "range"),
        "session_label": result.get("session_label", ""),
        "action_fa": result.get("action_fa", ""),
        "explanation": result.get("explanation", ""),
        "sl": sl_tp.get("sl"),
        "tp": sl_tp.get("tp"),
        "rr": result.get("rr"),
        "tp_levels": result.get("tp_levels"),
        "rr_gross": sl_tp.get("rr_gross"),
        "rr_net": sl_tp.get("rr_net"),
        # fee_pct is retained for compatibility; it may include modeled
        # spread/slippage in addition to the round-trip exchange fee.
        "fee_pct": sl_tp.get("fee_pct"),
        "round_trip_cost_pct": sl_tp.get("round_trip_cost_pct", sl_tp.get("fee_pct")),
        "fee_ratio": sl_tp.get("fee_ratio"),
        "breakeven_pct": sl_tp.get("breakeven_pct"),
        "is_worthwhile": sl_tp.get("is_worthwhile"),
        "timeframe_viable": sl_tp.get("timeframe_viable"),
        "sl_tp_scaled": sl_tp.get("sl_tp_scaled", False),
        "scale_factor": sl_tp.get("scale_factor"),
        "scale_reason": sl_tp.get("scale_reason"),
        "original_sl": sl_tp.get("original_sl"),
        "original_tp": sl_tp.get("original_tp"),
        "rr_decay_pct": sl_tp.get("rr_decay_pct"),
        "execution_cost": sl_tp.get("execution_cost"),
        "sl_tp_type": sl_tp.get("type"),
        "atr": float(result.get("atr") or 0.0),
        "atr_mult_sl": float(sl_tp.get("effective_sl_mult") or 1.0),
        "atr_mult_tp": float(sl_tp.get("effective_tp_mult") or 1.5),
        "support": result.get("support", 0.0),
        "resistance": result.get("resistance", 0.0),
        "pivots": result.get("pivots", {}),
        "swings": result.get("swings", {}),
        "fibonacci": result.get("fibonacci", {}),
        "groups": result.get("groups", {}),
        "votes_long": result.get("votes_long", 0),
        "votes_short": result.get("votes_short", 0),
        "votes_neutral": result.get("votes_neutral", 0),
        "required_votes": result.get("required_votes"),
        "adx_ok": result.get("adx_ok"),
        "thresholds_used": result.get("thresholds_used", {}),
        "reasons": result.get("reasons", []),
        "scenarios": result.get("scenarios", []),
        "traps": result.get("traps", {}),
        "traps_summary": result.get("traps_summary", {}),
        "divergence": result.get("divergence", {}),
        "orderbook": result.get("orderbook"),
        "fundamental_lines": result.get("fundamental_lines") or [],
        "multi_tf_info": result.get("multi_tf_info", ""),
        "multi_tf_ok": result.get("multi_tf_ok", True),
        "allow_short": result.get("allow_short", True),
        "is_boring_market": result.get("is_boring_market", False),
        "neutral_explain": result.get("neutral_explain", {}),
        "deep_analysis": "",
        "checklist": {},
        "ai_export": "",
        "close_series": result.get("close_series", []),
        "fingerprint": fingerprint,
        "analyzer_version": ANALYZER_VERSION,
        "pre_breakout": result.get("pre_breakout", {}),
        "pre_breakout_score": result.get("pre_breakout_score", 0),
        "is_pre_breakout": result.get("is_pre_breakout", False),
        "trend_predicted_at_entry": result.get("trend_predicted_at_entry", "flat"),
        "pump_score": result.get("pump_score", 0.0),
        "dump_score": result.get("dump_score", 0.0),
        "pump_warning": result.get("pump_warning", "none"),
        "pump_type": result.get("pump_type", "none"),
        "suggested_entry": result.get("suggested_entry"),
        "suggested_entry_method": result.get("suggested_entry_method"),
        "suggested_entry_distance_pct": result.get("suggested_entry_distance_pct"),
        "strategy_name": result.get("strategy_name", ""),
    }

    if include_extras:
        try:
            tfs_one = {tf_name: result}
            output["deep_analysis"] = build_analysis_paragraph(
                ticker=ticker,
                name=ticker_name or ticker,
                tfs=tfs_one,
                gsr=None,
                risk_profile=risk_profile,
                tf_name=tf_name,
            )
        except Exception as e:
            logger.warning(f"[Analyzer] deep_analysis: {e}")

        try:
            tfs_one = {tf_name: result}
            items, pct, final, color = build_checklist_weighted(
                tfs_one, main_tf=tf_name, strategy=strategy
            )
            output["checklist"] = {
                "items": items,
                "percentage": pct,
                "final": final,
                "final_color": color,
            }
        except Exception as e:
            logger.warning(f"[Analyzer] checklist: {e}")

        try:
            output["ai_export"] = _build_ai_export(
                ticker=ticker,
                name=ticker_name or ticker,
                tf_name=tf_name,
                analysis={**result, **output},
                tfs_data={tf_name: result},
                df=df,
            )
        except Exception as e:
            logger.warning(f"[Analyzer] ai_export: {e}")

    output["market_type"] = market_type
    output["risk_profile"] = risk_profile

    _record_signal_safe(
        ticker,
        ticker_name,
        tf_name,
        source,
        market_type,
        risk_profile,
        strategy,
        output,
        skip_record,
    )

    guarded = _apply_tabdeal_signal_guard(
        output, ticker, tf_name, market_type, risk_profile, strategy
    )

    if use_cache:
        ttl = get_ttl(tf_name)
        analysis_cache.set(cache_key, guarded, ttl)
        analysis_cache.set(fp_key, fingerprint, ttl)

    return guarded


# Pre-warm only the default BTC/USDT market to keep first-visit latency low
# without spending startup resources on secondary symbols.
_PREWARM_SYMBOLS = [
    ("BTC-USD", "nobitex", "futures"),
]
_PREWARM_TIMEFRAMES = ["۱۵ دقیقه", "۱ ساعت", "۵ دقیقه", "۳۰ دقیقه", "روزانه", "۱ دقیقه"]


def prewarm_cache():
    """Warm the default BTC/USDT analysis cache after startup."""
    def _warm_one(ticker, source, market_type):
        for tf in _PREWARM_TIMEFRAMES:
            try:
                analyze(
                    ticker=ticker,
                    source=source,
                    tf_name=tf,
                    market_type=market_type,
                    risk_profile="aggressive",
                    strategy="swing",
                    include_extras=True,
                    use_cache=True,
                    skip_record=True,
                )
            except Exception as e:
                logger.debug(f"[Prewarm] {ticker} {tf}: {e!r}")

    try:
        # Sequential work limits CPU/network bursts during API startup.
        for ticker, source, mt in _PREWARM_SYMBOLS:
            _warm_one(ticker, source, mt)
        logger.info("[Prewarm] ✅ BTC/USDT timeframe cache warmed")
    except Exception as e:
        logger.warning(f"[Prewarm] خطا: {e!r}")


_MAX_TF_WORKERS = 2


import time as _time
from threading import Lock as _Lock

# 🔴 فاز ۱۴.۹.۵ — cache سراسری برای /analyze/multi (TTL=60s)
_multi_cache: dict = {}
_multi_cache_lock = _Lock()
_MULTI_CACHE_TTL = 10  # short-lived response deduplication only


def _make_multi_cache_key(
    ticker: str,
    source: str,
    market_type: str,
    risk_profile: str,
    strategy: str,
    tf_list: list[str] | None,
    ticker_name: str = "",
    main_tf: str | None = None,
) -> str:
    # Order and duplicate timeframe selections do not change analysis semantics.
    # Keep default and explicit requests separate because strategy filtering applies
    # only to the default list.
    timeframe_key = (
        "default"
        if tf_list is None
        else ",".join(sorted({str(tf).strip() for tf in tf_list if str(tf).strip()}))
    )
    return (
        f"analyzer={ANALYZER_VERSION}|{str(ticker).strip().upper()}|{str(source).strip().lower()}|"
        f"{str(market_type).strip().lower()}|{str(risk_profile).strip().lower()}|"
        f"{str(strategy).strip().lower()}|name={str(ticker_name).strip().casefold()}|tf={timeframe_key}|"
        f"main_tf={str(main_tf or '').strip()}"
    )


def analyze_multi_tf(
    ticker: str,
    source: str = "nobitex",
    tf_list: list[str] = None,
    market_type: str = "spot",
    risk_profile: str = "aggressive",
    ticker_name: str = "",
    strategy: str = "swing",
    main_tf: str | None = None,
) -> dict:
    # Shared, short-lived response cache (TTL=10s).
    _key = _make_multi_cache_key(
        ticker, source, market_type, risk_profile, strategy, tf_list,
        ticker_name=ticker_name,
        main_tf=main_tf,
    )
    _now = _time.time()

    # Opportunistically purge expired entries while preserving live results.
    with _multi_cache_lock:
        expired_keys = [
            key for key, entry in _multi_cache.items()
            if _now - entry["at"] >= _MULTI_CACHE_TTL
        ]
        for expired_key in expired_keys:
            _multi_cache.pop(expired_key, None)
        _entry = _multi_cache.get(_key)
        if _entry is not None:
            logger.debug("[AnalyzeMulti] cache HIT")
            return _entry["data"]

    # 🔴 فاز ۱۶.۵.۱ — single-flight: اگه cache miss، فقط یک نفر محاسبه کنه
    # بقیه منتظر قفل می‌مونن، بعد cache HIT می‌خورن
    with key_lock(f"multi:{_key}"):
        # دوباره چک کن — شاید یکی دیگه هم‌زمان محاسبه کرده
        _now2 = _time.time()
        with _multi_cache_lock:
            _entry = _multi_cache.get(_key)
            if _entry and (_now2 - _entry["at"]) < _MULTI_CACHE_TTL:
                logger.debug("[AnalyzeMulti] cache HIT after lock")
                return _entry["data"]

        # Share market-only multi-timeframe results across API and Scheduler
        # processes in production. SQLite/local development keeps the bounded L1 cache.
        normalized_timeframes = (
            None
            if tf_list is None
            else list(dict.fromkeys(
                str(value).strip() for value in tf_list if str(value).strip()
            ))
        )
        compute_kwargs = {
            "ticker": str(ticker).strip().upper(),
            "source": str(source).strip().lower(),
            "tf_list": normalized_timeframes,
            "market_type": str(market_type).strip().lower(),
            "risk_profile": str(risk_profile).strip().lower(),
            "ticker_name": ticker_name,
            "strategy": str(strategy).strip().lower(),
            "main_tf": main_tf,
        }
        def _compute_aligned():
            raw_results = _compute_multi_tf(**compute_kwargs)
            return _apply_multi_tf_quality_scores(
                raw_results, strategy=strategy, main_tf=main_tf
            )

        try:
            from api.database import engine, is_sqlite
            if is_sqlite:
                result = _compute_aligned()
            else:
                from sqlmodel import Session
                from services.shared_analysis_cache import get_or_compute_analysis_result

                with Session(engine) as db:
                    result, shared_hit = get_or_compute_analysis_result(
                        db,
                        cache_key=_key,
                        compute=_compute_aligned,
                        ttl_seconds=_MULTI_CACHE_TTL,
                    )
                if shared_hit:
                    logger.debug("[AnalyzeMulti] shared PostgreSQL cache hit")
        except SQLAlchemyError as exc:
            # Cache availability must never become analyzer availability.
            logger.debug(
                "[AnalyzeMulti] shared cache fallback error=%s",
                type(exc).__name__,
            )
            result = _compute_aligned()

        # ذخیره در cache
        with _multi_cache_lock:
            _multi_cache[_key] = {"data": result, "at": _time.time()}
            if len(_multi_cache) > 100:
                oldest = min(_multi_cache.items(), key=lambda kv: kv[1]["at"])
                _multi_cache.pop(oldest[0], None)

        return result


def _compute_multi_tf(
    ticker: str,
    source: str,
    tf_list: list[str] = None,
    market_type: str = "spot",
    risk_profile: str = "aggressive",
    ticker_name: str = "",
    strategy: str = "swing",
    main_tf: str | None = None,
) -> dict:
    """
    محاسبه‌ی واقعی analyze_multi_tf — فقط از طریق analyze_multi_tf صدا زده می‌شه.
    """
    # Default analysis is scoped to the strategy's declared timeframe universe.
    # Explicit tf_list values remain caller-controlled but are still validated
    # against the canonical engine timeframe names.
    if tf_list is None:
        from core.strategies import get_strategy
        recommended = get_strategy(strategy).get("recommended_tfs", TF_NAMES)
        tf_list = [tf for tf in TF_NAMES if tf in recommended]
    else:
        tf_list = [tf for tf in tf_list if tf in TF_NAMES]

    if main_tf in tf_list:
        tf_list = [main_tf] + [tf for tf in tf_list if tf != main_tf]

    if not ticker or not tf_list:
        return {}

    if len(tf_list) == 1:
        tf = tf_list[0]
        try:
            r = analyze(
                ticker=ticker,
                source=source,
                tf_name=tf,
                market_type=market_type,
                risk_profile=risk_profile,
                strategy=strategy,
                ticker_name=ticker_name,
                include_extras=False,
            )
            return {tf: r} if r else {}
        except Exception as exc:
            logger.warning(
                "[AnalyzeMulti] analysis failed ticker=%s source=%s market_type=%s "
                "risk_profile=%s strategy=%s timeframe=%s error=%s",
                ticker, source, market_type, risk_profile, strategy, tf,
                type(exc).__name__,
            )
            return {}

    def _one(tf: str):
        try:
            return analyze(
                ticker=ticker,
                source=source,
                tf_name=tf,
                market_type=market_type,
                risk_profile=risk_profile,
                strategy=strategy,
                ticker_name=ticker_name,
                include_extras=False,
            )
        except Exception as exc:
            logger.warning(
                "[AnalyzeMulti] analysis failed ticker=%s source=%s market_type=%s "
                "risk_profile=%s strategy=%s timeframe=%s error=%s",
                ticker, source, market_type, risk_profile, strategy, tf,
                type(exc).__name__,
            )
            return None

    raw: dict[str, Optional[dict]] = {}
    try:
        with ThreadPoolExecutor(
            max_workers=min(_MAX_TF_WORKERS, len(tf_list))
        ) as executor:
            future_to_tf = {executor.submit(_one, tf): tf for tf in tf_list}
            for future in as_completed(future_to_tf):
                tf = future_to_tf[future]
                try:
                    raw[tf] = future.result()
                except Exception:
                    raw[tf] = None
    except Exception:
        pass

    results: dict[str, dict] = {}
    for tf in tf_list:
        r = raw.get(tf)
        if r:
            if "close_series" not in r or not r["close_series"]:
                r["close_series"] = []
            results[tf] = r

    return results


def deep_analysis(
    ticker, name, tfs, gsr=None, risk_profile="aggressive", tf_name="۵ دقیقه"
):
    try:
        return build_analysis_paragraph(
            ticker=ticker,
            name=name,
            tfs=tfs,
            gsr=gsr,
            risk_profile=risk_profile,
            tf_name=tf_name,
        )
    except Exception:
        return "خطا در تولید تحلیل."


def checklist(tfs, main_tf="۵ دقیقه", strategy="swing"):
    try:
        items, pct, final, color = build_checklist_weighted(
            tfs,
            main_tf,
            strategy,
        )
        return {
            "items": items,
            "percentage": pct,
            "final": final,
            "final_color": color,
        }
    except Exception:
        return {
            "items": [],
            "percentage": 0,
            "final": "",
            "final_color": "yellow",
        }




def _apply_multi_tf_quality_scores(
    results: dict,
    strategy: str = "swing",
    main_tf: str | None = None,
) -> dict:
    """
    Apply one shared Swing alignment adjustment after all selected timeframe
    analyses are available. This is in-memory only; it never fetches candles.
    """
    strategy = str(strategy or "swing").strip().lower()
    if not isinstance(results, dict) or strategy != "swing":
        return results

    # Use immutable pre-adjustment signals so results do not depend on dict
    # insertion order or on which timeframe the user requested as primary.
    base_signals = {
        tf: item.get("signal", "")
        for tf, item in results.items()
        if isinstance(item, dict)
    }

    for tf in list(results):
        item = results.get(tf)
        if not isinstance(item, dict):
            continue

        raw_direction = item.get("direction")
        if raw_direction is None:
            continue
        direction = str(raw_direction).lower()
        if direction not in {"long", "short"}:
            item["multi_tf_ok"] = True
            item["multi_tf_info"] = "بدون جهت قابل‌مقایسه"
            continue

        try:
            tf_index = TF_NAMES.index(tf)
        except ValueError:
            continue

        higher_results = []
        for higher_tf in TF_NAMES[tf_index + 1 :]:
            higher = results.get(higher_tf)
            if not isinstance(higher, dict):
                continue
            if higher.get("is_fallback") or higher.get("analysis_available") is False:
                continue
            higher_results.append((higher_tf, higher))

        base_score = item.get(
            "trade_quality_score_base",
            item.get("trade_quality_score", item.get("confidence", 0)),
        )
        if (
            isinstance(base_score, bool)
            or not isinstance(base_score, (int, float))
            or not math.isfinite(float(base_score))
        ):
            continue
        base_score = max(0, min(100, int(base_score)))
        item["trade_quality_score_base"] = base_score

        if not higher_results:
            item["multi_tf_ok"] = True
            item["multi_tf_info"] = "بدون تایم‌فریم بالاتر"
            item["trade_quality_score"] = base_score
            item["confidence"] = base_score
            item["confidence_tier"] = _confidence_tier(base_score)
            continue

        confirms = 0
        for higher_tf, higher in higher_results:
            higher_signal = base_signals.get(higher_tf, higher.get("signal", ""))
            if (
                direction == "long" and SigEnum.is_long(higher_signal)
            ) or (
                direction == "short" and SigEnum.is_short(higher_signal)
            ):
                confirms += 1

        total = len(higher_results)
        multi_tf_ok = confirms == total
        if multi_tf_ok:
            multiplier = 1.15
        elif confirms >= total / 2:
            multiplier = 1.08 * 0.9
        elif confirms == 0:
            multiplier = 0.75 * 0.9
        else:
            multiplier = 0.9

        multi_tf_info = f"تأیید {confirms} از {total} تایم‌فریم بالاتر"
        item["multi_tf_ok"] = multi_tf_ok
        item["multi_tf_info"] = multi_tf_info

        # Do not promote a neutral/forming signal into an active trade solely
        # because higher timeframes agree. Positive alignment only strengthens
        # an already directional signal; penalties can demote it.
        was_directional = SigEnum.is_directional(item.get("signal", ""))
        adjusted_score = (
            max(0, min(100, int(base_score * multiplier)))
            if was_directional
            else base_score
        )
        item["trade_quality_score"] = adjusted_score
        item["confidence"] = adjusted_score
        item["confidence_tier"] = _confidence_tier(adjusted_score)

        if was_directional:
            risk_profile = str(item.get("risk_profile") or "aggressive")
            market_type = str(item.get("market_type") or "futures")
            signal, explanation, action_fa = _determine_signal(
                direction=direction,
                confidence=adjusted_score,
                tier=item["confidence_tier"],
                min_conf=get_min_confidence(strategy, risk_profile),
                tf_name=tf,
                is_boring=bool(item.get("is_boring_market", False)),
                allow_short=bool(item.get("allow_short", True)),
                market_type=market_type,
                strategy=strategy,
            )
            item["signal"] = signal
            item["explanation"] = explanation
            item["action_fa"] = action_fa
            item["is_golden"] = adjusted_score >= 85 and SigEnum.is_directional(signal)

            if not SigEnum.is_directional(signal):
                for field in (
                    "sl", "tp", "rr", "tp_levels", "rr_gross", "rr_net",
                    "fee_pct", "round_trip_cost_pct", "fee_ratio",
                    "breakeven_pct", "sl_tp_type", "execution_cost",
                    "sl_tp_scaled", "scale_factor", "scale_reason",
                    "original_sl", "original_tp", "rr_decay_pct",
                    "suggested_entry", "suggested_entry_method",
                    "suggested_entry_distance_pct",
                ):
                    item[field] = None
                item["is_worthwhile"] = False
                item["timeframe_viable"] = False
                item["is_golden"] = False

    if main_tf in results and isinstance(results.get(main_tf), dict):
        results[main_tf]["checklist"] = checklist(results, main_tf, strategy)
    return results


def fear_greed(ticker, source="nobitex"):
    is_iranian_stock = bool(ticker) and not ticker[0].isascii()
    tf_name = "روزانه" if (source == "tsetmc" or is_iranian_stock) else "۱ ساعت"
    df = fetch_ohlcv(ticker, tf_name, source)
    if df is None or df.empty:
        return None
    try:
        value = compute_fear_greed(df)
        label, color, icon = _fear_greed_label(value)
        return {
            "ok": True,
            "ticker": ticker,
            "value": round(value, 1),
            "label": label,
            "color": color,
            "icon": icon,
        }
    except Exception:
        return None


def quote(ticker, source="nobitex"):
    # fetch_quote already handles TSETMC live quote and its historical fallback.
    # Avoid a second identical live request when the first request fails.
    is_iranian_stock = bool(ticker) and not ticker[0].isascii()
    effective_source = "tsetmc" if is_iranian_stock else source
    return fetch_quote(ticker, effective_source)


def sparkline(
    ticker: str, source: str = "nobitex", tf_name: str = "۵ دقیقه", limit: int = 30
) -> Optional[dict]:
    if not ticker:
        return None
    from core.contracts import (
        is_active_source,
        is_planned_source,
        is_source_analysis_tf_supported,
    )

    if not is_active_source(source) and not is_planned_source(source):
        return None
    if not is_source_analysis_tf_supported(tf_name, source):
        return None
    is_iranian_stock = not ticker[0].isascii()
    if is_iranian_stock:
        if tf_name != "روزانه":
            return None
        source = "tsetmc"
    df = fetch_ohlcv(ticker, tf_name, source, use_cache=True)
    if df is None or df.empty:
        return None
    try:
        close_series = [float(x) for x in df["close"].tail(limit).tolist()]
        if not close_series:
            return None
        from core.data_fetcher import get_data_source

        data_source = get_data_source(df, source)
        price = close_series[-1]
        if data_source == "tsetmc" or is_iranian_stock:
            try:
                from core.tsetmc_fetcher import fetch_tsetmc_live_quote

                live = fetch_tsetmc_live_quote(ticker)
                if _has_fresh_tsetmc_trade(live):
                    price = float(live["price"])
            except Exception:
                pass
        return {
            "ok": True,
            "ticker": ticker,
            "source": source,
            "timeframe": tf_name,
            "close_series": close_series,
            "price": price,
        }
    except Exception:
        return None
