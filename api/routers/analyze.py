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

from api.auth import get_current_user
from api.models import User

from api.deps import rate_limit_for, require_access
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
    result = await run_in_threadpool(
        analyze,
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

    result = await run_in_threadpool(
        analyze,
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
        raise HTTPException(
            status_code=404,
            detail=f"تحلیل برای {req.ticker} امکان‌پذیر نبود — دیتا کافی نیست",
        )

    return AnalyzeResponse(**result)


# ═══════════════════════════════════════════════════════════
# POST /analyze/multi — تحلیل چند TF
# ═══════════════════════════════════════════════════════════
@router.post("/multi", dependencies=[Depends(require_access)])
async def analyze_multi_endpoint(req: AnalyzeRequest, request: Request):
    """تحلیل نماد در همه تایم‌فریم‌ها (برای جدول TF)."""
    rate_limit_for(request, "analyze_multi", limit=30, window_sec=60)
    shared_semaphore = getattr(request.app.state, "analyze_multi_request_semaphore", None)
    if shared_semaphore is None:
        shared_semaphore = asyncio.Semaphore(2)
        request.app.state.analyze_multi_request_semaphore = shared_semaphore

    async with shared_semaphore:
        tfs = await run_in_threadpool(
            analyze_multi_tf,
            ticker=req.ticker,
            source=req.source,
            market_type=req.market_type,
            risk_profile=req.risk_profile,
            strategy=req.strategy,  # 🔴 فاز C
            ticker_name=req.ticker_name or req.ticker,
        )

    if not tfs:
        raise HTTPException(status_code=404, detail="تحلیل چند TF ناموفق بود")

    cl = (
        {}
        if req.source == "tabdeal"
        else await run_in_threadpool(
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

    tfs = await run_in_threadpool(
        analyze_multi_tf,
        ticker=ticker,
        source=source,
        market_type=market_type,
        risk_profile=risk_profile,
        ticker_name=ticker_name or ticker,
    )

    if not tfs:
        raise HTTPException(status_code=404, detail="تحلیل ناموفق بود")

    paragraph = await run_in_threadpool(
        deep_analysis,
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


@router.post("/quotes")
async def quote_batch_endpoint(
    payload: QuoteBatchRequest,
    request: Request,
    user: User = Depends(get_current_user),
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
    semaphore = asyncio.Semaphore(12)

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

    result = await run_in_threadpool(fear_greed, ticker, source)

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

    result = await run_in_threadpool(
        sparkline, ticker=ticker, source=source, tf_name=timeframe
    )
    if result is None:
        raise HTTPException(
            status_code=404,
            detail=f"سری قیمت برای {ticker} در دسترس نیست",
        )

    return SparklineResponse(**result)


from fastapi.responses import StreamingResponse
import json


@router.post("/multi-stream", dependencies=[Depends(require_access)])
async def analyze_multi_stream_endpoint(req: AnalyzeRequest, request: Request):
    """
    🔴 فاز ۱۶.۹ — استریم موازی و بهینه
    """
    rate_limit_for(request, "analyze_multi_stream", limit=12, window_sec=60)
    shared_semaphore = getattr(request.app.state, "analyze_multi_stream_semaphore", None)
    if shared_semaphore is None:
        shared_semaphore = asyncio.Semaphore(6)
        request.app.state.analyze_multi_stream_semaphore = shared_semaphore
    from services.analyzer_service import analyze
    from core.contracts import TF_NAMES
    from core.strategies import get_strategy

    # فیلتر TFهای مجاز
    strategy_cfg = get_strategy(req.strategy)
    # Never mutate the shared strategy configuration: concurrent requests
    # may select different main timeframes.
    allowed_tfs = list(strategy_cfg.get("recommended_tfs", TF_NAMES))

    # اولویت‌بندی: تایم‌فریم انتخابی کاربر اول باشه
    if req.timeframe in allowed_tfs:
        allowed_tfs.remove(req.timeframe)
        allowed_tfs.insert(0, req.timeframe)

    async def event_generator():
        import asyncio
        from fastapi.concurrency import run_in_threadpool

        # 🔴 محدودیت ۳ پردازش همزمان (برای جلوگیری از فشار به صرافی)
        semaphore = asyncio.Semaphore(3)

        async def process_tf(tf: str):
            queued_at = asyncio.get_running_loop().time()
            try:
                # Acquire the per-request slot first. Otherwise one request can
                # reserve all shared slots while its extra timeframe tasks wait
                # behind the local limit, starving other users' streams.
                async with semaphore:
                    worker_acquired_at = asyncio.get_running_loop().time()
                    async with shared_semaphore:
                        shared_acquired_at = asyncio.get_running_loop().time()
                        analysis_started_at = shared_acquired_at
                        # Only the selected timeframe computes heavy extras.
                        needs_extras = tf == req.timeframe
                        res = await run_in_threadpool(
                            analyze,
                            ticker=req.ticker,
                            source=req.source,
                            tf_name=tf,
                            market_type=req.market_type,
                            risk_profile=req.risk_profile,
                            strategy=req.strategy,
                            ticker_name=req.ticker_name,
                            include_extras=needs_extras,
                            skip_record=True,
                        )
                        completed_at = asyncio.get_running_loop().time()
                        logger.debug(
                            "[StreamTiming] ticker=%s source=%s tf=%s "
                            "worker_wait_ms=%.1f shared_wait_ms=%.1f analyze_ms=%.1f",
                            req.ticker, req.source, tf,
                            (worker_acquired_at - queued_at) * 1000,
                            (shared_acquired_at - worker_acquired_at) * 1000,
                            (completed_at - analysis_started_at) * 1000,
                        )
                        if res:
                            return (
                                tf,
                                f"data: {json.dumps({tf: res}, ensure_ascii=False)}\n\n",
                            )
            except Exception as e:
                logger.error(f"[Stream] {tf} failed: {e}")
            return (tf, None)

        # Keep the selected timeframe first, then stream the remaining rows
        # as soon as each analysis completes.
        main_tf = allowed_tfs[0]
        rest_tfs = allowed_tfs[1:]
        main_result = await process_tf(main_tf)
        if main_result[1]:
            yield main_result[1]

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

        yield "data: [DONE]\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")
