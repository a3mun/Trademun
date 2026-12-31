"""
api/routers/analyze.py
Endpointهای تحلیل
============================================================
- POST /analyze              → تحلیل یک نماد (کامل)
- POST /analyze/multi        → تحلیل چند TF
- GET  /analyze/deep         → پاراگراف تحلیل عمیق
- GET  /analyze/quote        → قیمت لحظه‌ای
- GET  /analyze/fear-greed   → شاخص ترس و طمع
- GET  /analyze/sparkline    → نمودار سبک
"""

import asyncio
import logging
import re

from fastapi import APIRouter, HTTPException, Request, Depends
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from api.models import User

from api.deps import (
    get_current_user_detached,
    rate_limit_for,
    require_access,
    require_access_detached,
)
from api.analysis_limiter import run_analysis
from core.data_diagnostics import begin_data_diagnostics, get_data_diagnostics, forex_data_error_message
from core.contracts import is_source_analysis_tf_supported
from api.schemas import (
    AnalyzeRequest,
    AnalyzeResponse,
    FearGreedResponse,
    QuoteResponse,
    SparklineResponse,
)
from services.analyzer_service import (
    analyze,
    analyze_multi_tf,
    checklist,
    deep_analysis,
    fear_greed,
    sparkline,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/analyze", tags=["Analyze"])


# ═══════════════════════════════════════════════════════════
# GET /analyze/public-levels — فقط سطوح قیمت عمومی، بدون افشای سیگنال
# ═══════════════════════════════════════════════════════════
@router.get("/public-levels")
async def public_levels_endpoint(
    request: Request,
    ticker: str,
    source: str = "nobitex",
    timeframe: str = "۵ دقیقه",
    market_type: str = "spot",
    risk_profile: str = "aggressive",
):
    rate_limit_for(request, "public_levels", limit=20, window_sec=60)
    if source not in {"nobitex", "bitpin", "wallex", "tabdeal", "forex", "tsetmc"}:
        raise HTTPException(status_code=400, detail="منبع بازار نامعتبر است")
    if not re.fullmatch(r"[\w.\-]{1,40}", ticker, flags=re.UNICODE):
        raise HTTPException(status_code=400, detail="نماد نامعتبر است")
    result = await run_analysis(request, analyze,
        ticker=ticker,
        source=source,
        tf_name=timeframe,
        market_type=market_type,
        risk_profile=risk_profile,
        ticker_name=ticker,
        include_extras=False,
        use_cache=True,
        skip_record=True,
    )
    if not result:
        raise HTTPException(status_code=404, detail="سطوح قیمت در دسترس نیست")
    if result.get("analysis_available") is False:
        raise HTTPException(status_code=404, detail="سطوح تحلیلی برای تبدیل ارائه نمی‌شود")
    # خروجی allowlist است؛ جهت، نوع سیگنال، اطمینان، ورود، حدضرر و اهداف هرگز عمومی نمی‌شوند.
    return {
        "ok": True,
        "ticker": ticker,
        "source": source,
        "price": result.get("price"),
        "support": result.get("support"),
        "resistance": result.get("resistance"),
        "pivots": {key: (result.get("pivots") or {}).get(key) for key in ("s1", "s2", "s3", "r1", "r2", "r3")},
    }


# ═══════════════════════════════════════════════════════════
# POST /analyze — تحلیل کامل یک نماد
# ═══════════════════════════════════════════════════════════
@router.post("", response_model=AnalyzeResponse, dependencies=[Depends(require_access)])
async def analyze_endpoint(req: AnalyzeRequest, request: Request):
    """تحلیل کامل یک نماد (شامل پاراگراف، چک‌لیست، AI export)"""
    rate_limit_for(request, "analyze", limit=60, window_sec=60)

    if req.source == "forex":
        begin_data_diagnostics()

    result = await run_analysis(request, analyze,
        ticker=req.ticker,
        source=req.source,
        tf_name=req.timeframe,
        market_type=req.market_type,
        risk_profile=req.risk_profile,
        strategy=req.strategy,  # 🔴 فاز C
        ticker_name=req.ticker_name or req.ticker,
        include_extras=True,
    )

    if result is None:
        detail = (
            forex_data_error_message(get_data_diagnostics())
            if req.source == "forex"
            else f"تحلیل برای {req.ticker} امکان‌پذیر نبود — دیتا کافی نیست"
        )
        raise HTTPException(status_code=404, detail=detail)

    return AnalyzeResponse(**result)


# ═══════════════════════════════════════════════════════════
# POST /analyze/multi — تحلیل چند TF
# ═══════════════════════════════════════════════════════════
@router.post("/multi", dependencies=[Depends(require_access)])
async def analyze_multi_endpoint(req: AnalyzeRequest, request: Request):
    """تحلیل نماد در همه تایم‌فریم‌ها (برای جدول TF)."""
    rate_limit_for(request, "analyze_multi", limit=30, window_sec=60)
    tfs = await run_analysis(
        request,
        analyze_multi_tf,
        ticker=req.ticker,
        source=req.source,
        market_type=req.market_type,
        risk_profile=req.risk_profile,
        strategy=req.strategy,  # 🔴 فاز C
        ticker_name=req.ticker_name or req.ticker,
        main_tf=req.timeframe,  # 🔴 جدید
    )

    if not tfs:
        raise HTTPException(status_code=404, detail="تحلیل چند TF ناموفق بود")

    cl = (
        {}
        if req.source == "tabdeal"
        else await run_analysis(
            request,
            checklist,
            tfs,
            req.timeframe,
            req.strategy,
        )
    )

    return {
        "ok": True,
        "ticker": req.ticker,
        "name": req.ticker_name or req.ticker,
        "timeframes": tfs,
        "checklist": cl,
    }


# ═══════════════════════════════════════════════════════════
# GET /analyze/deep — پاراگراف تحلیل عمیق
# ═══════════════════════════════════════════════════════════
@router.get("/deep", dependencies=[Depends(require_access)])
async def deep_analyze_endpoint(
    request: Request,
    ticker: str,
    source: str = "nobitex",
    timeframe: str = "۵ دقیقه",
    market_type: str = "spot",
    risk_profile: str = "aggressive",
    ticker_name: str = "",
):
    """تحلیل عمیق به صورت پاراگراف (تکنیکال + روانشناسی)"""
    rate_limit_for(request, "analyze_deep", limit=20, window_sec=60)

    if source == "tabdeal":
        return {
            "ok": True,
            "ticker": ticker,
            "name": ticker_name or ticker,
            "paragraph": "",
        }

    if not is_source_analysis_tf_supported(timeframe, source):
        raise HTTPException(
            status_code=404,
            detail="تحلیل عمیق برای این منبع و تایم‌فریم ارائه نمی‌شود",
        )

    tfs = await run_analysis(request, analyze_multi_tf,
        ticker=ticker,
        source=source,
        market_type=market_type,
        risk_profile=risk_profile,
        ticker_name=ticker_name or ticker,
    )

    if not tfs:
        raise HTTPException(status_code=404, detail="تحلیل ناموفق بود")

    paragraph = await run_analysis(request, deep_analysis,
        ticker,
        ticker_name or ticker,
        tfs,
        None,
        risk_profile,
        timeframe,
    )

    return {
        "ok": True,
        "ticker": ticker,
        "name": ticker_name or ticker,
        "paragraph": paragraph,
    }


class QuoteBatchItem(BaseModel):
    ticker: str = Field(min_length=1, max_length=40)
    source: str = Field(min_length=1, max_length=20)


class QuoteBatchRequest(BaseModel):
    items: list[QuoteBatchItem] = Field(min_length=1, max_length=200)

def _get_quotes_semaphore(request: Request) -> asyncio.Semaphore:
    app = getattr(request, "app", None)
    state = getattr(app, "state", None)
    if state is None:
        return asyncio.Semaphore(12)
    semaphore = getattr(state, "quotes_semaphore", None)
    if semaphore is None:
        semaphore = asyncio.Semaphore(12)
        state.quotes_semaphore = semaphore
    return semaphore

@router.post("/quotes")
async def quote_batch_endpoint(
    payload: QuoteBatchRequest,
    request: Request,
    user: User = Depends(get_current_user_detached),
):
    """قیمت چند نماد برای پایش هشدارها؛ یک درخواست گروهی با هم‌زمانی کنترل‌شده."""
    if not user.is_admin:
        rate_limit_for(request, "quotes_batch", limit=60, window_sec=60)

    allowed_sources = {"nobitex", "bitpin", "wallex", "tabdeal", "forex", "tsetmc"}
    unique: dict[tuple[str, str], None] = {}
    for item in payload.items:
        if item.source not in allowed_sources:
            raise HTTPException(status_code=400, detail="منبع قیمت نامعتبر است")
        if not re.fullmatch(r"[\w.\-]{1,40}", item.ticker, flags=re.UNICODE):
            raise HTTPException(status_code=400, detail="نماد نامعتبر است")
        unique[(item.ticker, item.source)] = None

    from services.analyzer_service import quote as get_quote
    semaphore = _get_quotes_semaphore(request)

    async def fetch_one(ticker: str, source: str) -> dict:
        async with semaphore:
            try:
                result = await run_in_threadpool(get_quote, ticker=ticker, source=source)
                price = float(result.get("price") or 0) if result else 0
                return {
                    "ticker": ticker,
                    "source": source,
                    "price": price if price > 0 else None,
                    "is_stale": bool(result.get("is_stale")) if result else True,
                }
            except Exception:
                logger.debug("[QuoteBatch] quote failed for %s/%s", ticker, source, exc_info=True)
                return {"ticker": ticker, "source": source, "price": None}

    items = await asyncio.gather(*(fetch_one(ticker, source) for ticker, source in unique))
    return {"ok": True, "items": items}


# ═══════════════════════════════════════════════════════════
# GET /analyze/quote — قیمت لحظه‌ای (سبک)
# ═══════════════════════════════════════════════════════════
@router.get("/quote", response_model=QuoteResponse)
async def quote_endpoint(
    request: Request,
    ticker: str,
    source: str = "nobitex",
):
    """قیمت لحظه‌ای — برای polling سبک هر ۱۵ ثانیه."""
    from services.analyzer_service import quote as get_quote

    rate_limit_for(request, "quote", limit=180, window_sec=60)

    semaphore = _get_quotes_semaphore(request)
    async with semaphore:
        result = await run_in_threadpool(get_quote, ticker=ticker, source=source)
    if result is None:
        raise HTTPException(status_code=404, detail=f"قیمت {ticker} در دسترس نیست")

    return QuoteResponse(**result)


# ═══════════════════════════════════════════════════════════
# GET /analyze/fear-greed — شاخص ترس و طمع
# ═══════════════════════════════════════════════════════════
@router.get("/fear-greed", response_model=FearGreedResponse)
async def fear_greed_endpoint(
    request: Request,
    ticker: str,
    source: str = "nobitex",
):
    """شاخص ترس و طمع برای یه نماد (0-100)"""
    rate_limit_for(request, "fear_greed", limit=60, window_sec=60)

    result = await run_analysis(request, fear_greed, ticker, source)

    if result is None:
        raise HTTPException(
            status_code=404,
            detail=f"محاسبه Fear & Greed برای {ticker} ناموفق بود",
        )

    return FearGreedResponse(**result)


# ═══════════════════════════════════════════════════════════
# GET /analyze/sparkline — نمودار سبک (فاز ۸)
# ═══════════════════════════════════════════════════════════
@router.get("/sparkline", response_model=SparklineResponse, dependencies=[Depends(require_access)])
async def sparkline_endpoint(
    request: Request,
    ticker: str,
    source: str = "nobitex",
    timeframe: str = "۵ دقیقه",
):
    """سری قیمت برای نمودار SignalCard — سبک و سریع."""
    rate_limit_for(request, "sparkline", limit=120, window_sec=60)

    if not is_source_analysis_tf_supported(timeframe, source):
        detail = (
            "تبدیل داده کندلی مستقل برای نمودار ارائه نمی‌کند"
            if source == "tabdeal"
            else "در والکس فقط نمودار تایم‌فریم یک ساعت و روزانه معتبر است"
            if source == "wallex"
            else "نمودار این تایم‌فریم برای منبع انتخاب‌شده ارائه نمی‌شود"
        )
        raise HTTPException(status_code=404, detail=detail)

    result = await run_analysis(
        request, sparkline, ticker=ticker, source=source, tf_name=timeframe
    )
    if result is None:
        raise HTTPException(
            status_code=404,
            detail=f"سری قیمت برای {ticker} در دسترس نیست",
        )

    return SparklineResponse(**result)


from fastapi.responses import StreamingResponse
import json


@router.post("/multi-stream", dependencies=[Depends(require_access_detached)])
async def analyze_multi_stream_endpoint(req: AnalyzeRequest, request: Request):
    """
    🔴 فاز ۱۶.۹ — استریم موازی و بهینه
    """
    rate_limit_for(request, "analyze_multi_stream", limit=12, window_sec=60)
    from services.analyzer_service import analyze, _apply_multi_tf_quality_scores, record_multi_tf_signals
    from core.contracts import TF_NAMES
    from core.strategies import get_strategy
    from api.analysis_timeframes import prioritize_timeframes

    # Strategy timeframes are an execution boundary, not just a ranking hint.
    # Keep the selected timeframe first while excluding frames outside the strategy.
    strategy_tfs = get_strategy(req.strategy).get("recommended_tfs", TF_NAMES)
    eligible_tfs = [
        tf for tf in TF_NAMES
        if tf in strategy_tfs and is_source_analysis_tf_supported(tf, req.source)
    ]
    if not eligible_tfs:
        raise HTTPException(
            status_code=422,
            detail="timeframe_not_supported_by_source_and_strategy",
        )
    allowed_tfs = prioritize_timeframes(req.timeframe, eligible_tfs)

    async def event_generator():
        import asyncio
        timeframe_semaphore = asyncio.Semaphore(2)
        all_results: dict[str, dict] = {}

        async def process_tf(tf: str, is_priority: bool = False):
            # Bound work spawned by one stream; the app-wide analysis limiter
            # still enforces the global API-container capacity.
            async with timeframe_semaphore:
                try:
                    needs_extras = tf == req.timeframe
                    res = await run_analysis(
                        request, analyze,
                        ticker=req.ticker,
                        source=req.source,
                        tf_name=tf,
                        market_type=req.market_type,
                        risk_profile=req.risk_profile,
                        strategy=req.strategy,
                        ticker_name=req.ticker_name,
                        include_extras=needs_extras,
                        skip_record=str(req.strategy or "").strip().lower() == "swing",
                    )
                    if res:
                        all_results[tf] = res
                        return (tf, f"data: {json.dumps({tf: res}, ensure_ascii=False)}\n\n")
                except Exception as e:
                    logger.error("[Stream] %s failed: %s", tf, e)
                return (tf, None)

        # 🔴 مرحله ۱: تایم‌فریم اصلی رو فوراً بفرست (بدون معطلی)
        main_tf = allowed_tfs[0]
        rest_tfs = allowed_tfs[1:]

        main_result = await process_tf(main_tf, is_priority=True)
        if main_result[1]:
            yield main_result[1]

        # 🔴 مرحله ۲: بقیه رو موازی بفرست (هر کدوم زودتر آماده شد، زودتر بره)
        tasks = [asyncio.create_task(process_tf(tf)) for tf in rest_tfs]
        try:
            for future in asyncio.as_completed(tasks):
                tf, result = await future
                if result:
                    yield result
        finally:
            pending = [task for task in tasks if not task.done()]
            for task in pending:
                task.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)

        # Re-emit the completed timeframe set with the same shared Swing
        # quality/alignment score used by the bot. This is in-memory only.
        if str(req.strategy or "").lower() == "swing" and all_results:
            _apply_multi_tf_quality_scores(
                all_results, strategy=req.strategy, main_tf=main_tf
            )
            await run_in_threadpool(
                record_multi_tf_signals,
                all_results,
                ticker=req.ticker,
                source=req.source,
                market_type=req.market_type,
                risk_profile=req.risk_profile,
                strategy=req.strategy,
                ticker_name=req.ticker_name,
            )
            update_fields = (
                "confidence",
                "trade_quality_score",
                "trade_quality_score_base",
                "confidence_tier",
                "signal",
                "explanation",
                "action_fa",
                "is_golden",
                "multi_tf_ok",
                "multi_tf_info",
                "checklist",
                "sl",
                "tp",
                "rr",
                "tp_levels",
                "rr_gross",
                "rr_net",
                "fee_pct",
                "round_trip_cost_pct",
                "fee_ratio",
                "breakeven_pct",
                "sl_tp_type",
                "execution_cost",
                "sl_tp_scaled",
                "scale_factor",
                "scale_reason",
                "original_sl",
                "original_tp",
                "rr_decay_pct",
                "suggested_entry",
                "suggested_entry_method",
                "suggested_entry_distance_pct",
                "is_worthwhile",
                "timeframe_viable",
            )
            for tf in allowed_tfs:
                result = all_results.get(tf)
                if not isinstance(result, dict):
                    continue
                partial = {
                    field: result[field]
                    for field in update_fields
                    if field in result
                }
                partial["__partial_update"] = True
                yield f"data: {json.dumps({tf: partial}, ensure_ascii=False)}\n\n"

        yield "data: [DONE]\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")
