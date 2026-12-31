"""api/routers/backtest.py — راستی‌آزمایی endpoints (نسخه ۴.۱)"""

import logging
import secrets
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlmodel import Session, select
from sqlalchemy import func
from api.models import SignalLog, SiteStatsOverride
from api.database import get_session
from api.deps import rate_limit_for, require_access
from api.models import SignalLog
from api.schemas import BacktestResponse, BacktestStats
from api.config import settings
from services.backtest_service import (
    backtest_all,
    compute_stats,
    compute_stats_by_strategy,
    compute_stats_by_tf,
    get_site_stats,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/backtest", tags=["Backtest"])


@router.get("", response_model=BacktestResponse)
async def backtest_stats(
    tf: str = "",
    source: str = "",
    time_filter: str = "all",
    risk_profile: str = "",
    strategy: str = "",
    limit: int = Query(default=100, ge=50, le=500),
):
    stats = await run_in_threadpool(
        compute_stats,
        tf=tf,
        source=source,
        time_filter=time_filter,
        risk_profile=risk_profile,
        limit=limit,
        strategy=strategy,
    )
    stats.setdefault("avg_rr_net", None)
    stats.setdefault("trend_correct", 0)
    stats.setdefault("trend_wrong", 0)
    stats.setdefault("trend_accuracy", 0.0)
    # These metrics are not computed by the signal-hit backtest. Return null,
    # not a fabricated zero that could be mistaken for a measured result.
    stats.setdefault("tp_hit_rate", None)
    stats.setdefault("avg_tp_level", None)
    stats.setdefault("profit_factor", None)
    stats.setdefault("avg_rr", None)
    stats.setdefault("expectancy", None)
    return BacktestResponse(stats=BacktestStats(**stats), items=[])


@router.get("/history", dependencies=[Depends(require_access)])
async def backtest_history(
    limit: int = Query(default=500, ge=10, le=500),
    status: str = "all",
    tf: str = "",
    source: str = "",
    risk_profile: str = "",
    strategy: str = "",
    session: Session = Depends(get_session),
):
    stmt = select(SignalLog)
    if status == "pending":
        stmt = stmt.where(SignalLog.result.is_(None)).where(SignalLog.expired == False)
    elif status == "win":
        stmt = stmt.where(SignalLog.result == "win")
    elif status == "loss":
        stmt = stmt.where(SignalLog.result == "loss")
    elif status == "expired":
        stmt = stmt.where(SignalLog.expired == True)
    if tf:
        stmt = stmt.where(SignalLog.tf == tf)
    if source:
        stmt = stmt.where(SignalLog.source == source)
    if risk_profile:
        stmt = stmt.where(SignalLog.risk_profile == risk_profile)
    if strategy:
        stmt = stmt.where(SignalLog.strategy == strategy)
    stmt = stmt.order_by(SignalLog.timestamp.desc()).limit(limit)
    rows = session.exec(stmt).all()
    return {
        "ok": True,
        "total": len(rows),
        "items": [
            {
                "id": r.id,
                "timestamp": r.timestamp.isoformat(),
                "ticker": r.ticker,
                "name": r.name,
                "source": r.source,
                "signal": r.signal,
                "direction": r.direction,
                "confidence": r.confidence,
                "price": r.price,
                "sl": r.sl,
                "tp": r.tp,
                "tf": r.tf,
                "market_type": r.market_type,
                "risk_profile": r.risk_profile,
                "strategy": r.strategy or "swing",
                "result": r.result,
                "result_time": r.result_time.isoformat() if r.result_time else None,
                "exit_price": r.exit_price,
                "expired": r.expired,
                "expired_at_price": r.expired_at_price,
                "expired_pnl_pct": r.expired_pnl_pct,
                "expired_bias": r.expired_bias,
                "tp_hit_level": r.tp_hit_level,
                "timeout_planned_min": r.timeout_planned_min,
                "exit_reason": r.exit_reason,
            }
            for r in rows
        ],
    }


@router.post("/run", dependencies=[Depends(require_access)])
async def backtest_run():
    try:
        result = await run_in_threadpool(backtest_all, 500)
        return {"ok": True, **result}
    except Exception as e:
        logger.exception("[Backtest/manual] خطا")
        return {"ok": False, "error": "خطا در اجرای بک‌تست", "checked": 0, "updated": 0, "errors": 1}


def _require_reset_admin(request: Request) -> None:
    admin_key = (settings.ADMIN_API_KEY or "").strip()
    if not admin_key:
        raise HTTPException(status_code=503, detail="کلید ادمین تنظیم نشده")
    provided = request.headers.get("X-API-Key", "").strip()
    if not provided:
        raise HTTPException(status_code=401, detail="X-API-Key لازم است")
    if not secrets.compare_digest(provided.encode("utf-8"), admin_key.encode("utf-8")):
        raise HTTPException(status_code=403, detail="کلید معتبر نیست")


def _reset_range(start_at: datetime, end_at: datetime):
    if start_at.tzinfo is None or end_at.tzinfo is None:
        raise HTTPException(status_code=422, detail="تاریخ‌ها باید timezone داشته باشند")
    start_utc = start_at.astimezone(timezone.utc)
    end_utc = end_at.astimezone(timezone.utc)
    if start_utc < datetime(2026, 12, 2, tzinfo=timezone.utc):
        raise HTTPException(status_code=400, detail="حذف قبل از 2026-12-02 مجاز نیست")
    if end_utc <= start_utc or end_utc > datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="بازه زمانی نامعتبر است")
    return start_utc, end_utc


@router.get("/reset/preview")
async def backtest_reset_preview(
    request: Request,
    start_at: datetime = Query(...),
    session: Session = Depends(get_session),
):
    _require_reset_admin(request)
    start_utc = start_at.astimezone(timezone.utc) if start_at.tzinfo else None
    if start_utc is None or start_utc < datetime(2026, 12, 2, tzinfo=timezone.utc):
        raise HTTPException(status_code=400, detail="تاریخ شروع باید timezone داشته و از 2026-12-02 زودتر نباشد")
    end_utc = datetime.now(timezone.utc)
    if end_utc <= start_utc or end_utc > datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="بازه زمانی نامعتبر است")
    rows = session.exec(
        select(SignalLog)
        .where(SignalLog.timestamp >= start_utc)
        .where(SignalLog.timestamp < end_utc)
    ).all()
    return {
        "ok": True,
        "start_at": start_utc.isoformat(),
        "end_at": end_utc.isoformat(),
        "matched": len(rows),
        "preserved_before": session.exec(
            select(func.count()).select_from(SignalLog).where(SignalLog.timestamp < start_utc)
        ).one(),
        "preserved_after": session.exec(
            select(func.count()).select_from(SignalLog).where(SignalLog.timestamp >= end_utc)
        ).one(),
    }


@router.delete("/reset")
async def backtest_reset(
    request: Request,
    start_at: datetime = Query(...),
    end_at: datetime = Query(...),
    expected_count: int = Query(..., ge=0),
    session: Session = Depends(get_session),
):
    _require_reset_admin(request)
    start_utc, end_utc = _reset_range(start_at, end_at)
    rows = session.exec(
        select(SignalLog)
        .where(SignalLog.timestamp >= start_utc)
        .where(SignalLog.timestamp < end_utc)
    ).all()
    if len(rows) != expected_count:
        raise HTTPException(
            status_code=409,
            detail="تعداد سیگنال‌ها پس از پیش‌نمایش تغییر کرده؛ دوباره پیش‌نمایش بگیرید",
        )
    for row in rows:
        session.delete(row)
    session.commit()
    return {
        "ok": True,
        "deleted": len(rows),
        "preserved_before": True,
        "range_start": start_utc.isoformat(),
        "range_end": end_utc.isoformat(),
    }


@router.get("/by-strategy")
async def backtest_stats_by_strategy(
    time_filter: str = Query(default="all"),
    risk_profile: str = Query(default=""),
    tf: str = Query(default=""),
    source: str = Query(default=""),
    limit: int = Query(default=100, ge=50, le=500),
):
    data = await run_in_threadpool(
        compute_stats_by_strategy,
        tf=tf,
        source=source,
        time_filter=time_filter,
        risk_profile=risk_profile,
        limit=limit,
    )
    return {"ok": True, "items": data}


@router.get("/by-tf")
async def backtest_stats_by_tf(
    time_filter: str = Query(default="all"),
    risk_profile: str = Query(default=""),
    source: str = Query(default=""),
    limit: int = Query(default=100, ge=50, le=500),
    strategy: str = Query(default=""),
):
    data = await run_in_threadpool(
        compute_stats_by_tf,
        source=source,
        time_filter=time_filter,
        risk_profile=risk_profile,
        limit=limit,
        strategy=strategy,
    )
    return {"ok": True, "items": data}


@router.get("/site-stats")
async def backtest_site_stats(
    time_filter: str = Query(default="all", pattern="^(all|7d|30d)$"),
    tf: str = "",
    risk_profile: str = "",
    confidence_bucket: str = Query(
        default="", pattern="^(|lt40|40_49|50_59|60_69|70p)$"
    ),
    limit: int = Query(default=500, ge=50, le=500),
    session: Session = Depends(get_session),
):
    """آمار عمومی تجمیعی؛ فقط داده آماری، بدون افشای رکوردهای منفرد."""

    data = await run_in_threadpool(
        get_site_stats,
        time_filter=time_filter,
        tf=tf,
        risk_profile=risk_profile,
        confidence_bucket=confidence_bucket,
        limit=limit,
    )

    visibility = session.exec(
        select(SiteStatsOverride).where(SiteStatsOverride.key == "is_hidden")
    ).first()

    is_hidden = visibility.is_hidden if visibility else False

    return {
        "ok": True,
        **data,
        "is_hidden": is_hidden,
    }


class RecordRequest(BaseModel):
    ticker: str
    source: str = "nobitex"
    timeframe: str = "۵ دقیقه"
    market_type: str = "futures"
    risk_profile: str = "aggressive"
    ticker_name: str = ""


@router.post("/record", dependencies=[Depends(require_access)])
async def backtest_record(req: RecordRequest):
    from services.analyzer_service import analyze_multi_tf

    results = await run_in_threadpool(
        analyze_multi_tf,
        ticker=req.ticker,
        source=req.source,
        market_type=req.market_type,
        risk_profile=req.risk_profile,
        ticker_name=req.ticker_name or req.ticker,
        strategy="swing",
        main_tf=req.timeframe,
    )
    result = results.get(req.timeframe) if isinstance(results, dict) else None
    if result is None:
        return {"ok": False, "error": "تحلیل ناموفق بود"}
    return {
        "ok": True,
        "ticker": req.ticker,
        "signal": result.get("signal", ""),
        "confidence": result.get("confidence", 0),
        "trade_quality_score": result.get("trade_quality_score", result.get("confidence", 0)),
        "multi_tf_ok": result.get("multi_tf_ok"),
        "multi_tf_info": result.get("multi_tf_info"),
    }
