"""Privacy-preserving, aggregated page-view counter."""
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlmodel import Session

from api.database import get_session
from api.deps import rate_limit_for

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.post("/page-view")
async def track_page_view(
    request: Request,
    session: Session = Depends(get_session),
):
    # IP is used transiently by the in-memory rate limiter and is never persisted.
    rate_limit_for(request, "page_view", limit=60, window_sec=60)
    today = datetime.now(ZoneInfo("Asia/Tehran")).date()
    session.execute(
        text(
            """
            INSERT INTO site_traffic_daily (visit_date, page_views)
            VALUES (:visit_date, 1)
            ON CONFLICT (visit_date)
            DO UPDATE SET page_views = site_traffic_daily.page_views + 1
            """
        ),
        {"visit_date": today},
    )
    session.commit()
    return {"ok": True}
