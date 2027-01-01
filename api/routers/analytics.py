"""Privacy-preserving, aggregated page-view, visitor, and referrer tracking."""
import hashlib
from datetime import datetime
from typing import Optional
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlmodel import Session

from api.database import get_session
from api.deps import rate_limit_for
from api.models import User

router = APIRouter(prefix="/analytics", tags=["Analytics"])

_SAME_SITE_HOSTS = {"trademun.ir", "www.trademun.ir", "localhost", "127.0.0.1"}
_SEARCH_PREFIXES = ("bing.", "duckduckgo.", "yahoo.", "yandex.", "ecosia.", "baidu.")
_SOCIAL_MARKERS = (
    "t.me",
    "telegram.",
    "instagram.",
    "x.com",
    "twitter.",
    "linkedin.",
    "youtube.",
    "youtu.be",
    "aparat.",
    "eitaa.",
    "bale.",
    "rubika.",
    "facebook.",
    "reddit.",
)


class PageViewPayload(BaseModel):
    referrer: Optional[str] = None


def classify_traffic_source(referrer: Optional[str]) -> tuple[str, str]:
    """Classify a referrer URL into (source_category, normalized_host)."""
    raw = str(referrer or "").strip()
    if not raw:
        return ("direct", "direct")
    try:
        parsed = urlparse(raw if "://" in raw else f"https://{raw}")
        host = (parsed.hostname or "").strip().lower().rstrip(".")
    except Exception:
        return ("direct", "direct")
    if not host or host in _SAME_SITE_HOSTS:
        return ("direct", "direct")
    if host.startswith("www."):
        host = host[4:]
    host = host[:64]
    if "google." in host:
        return ("google", host)
    if any(host.startswith(prefix) or f".{prefix}" in host for prefix in _SEARCH_PREFIXES):
        return ("search", host)
    if any(marker in host for marker in _SOCIAL_MARKERS):
        return ("social", host)
    return ("referral", host)


def build_daily_visitor_hash(
    *,
    visit_date_iso: str,
    client_ip: str,
    user_agent: str,
    user_id: Optional[int] = None,
) -> str:
    """Return a non-reversible daily-salted SHA-256 hash; raw IP/IDs are never persisted."""
    identity = f"u:{user_id}" if user_id is not None else f"g:{client_ip}|{user_agent[:120]}"
    digest = hashlib.sha256(f"{visit_date_iso}|{identity}".encode("utf-8")).hexdigest()
    return digest


def _try_resolve_member_id(request: Request, session: Session) -> Optional[int]:
    """Best-effort optional auth check without ever rejecting guests."""
    auth_header = str(request.headers.get("authorization") or "").strip()
    if not auth_header.lower().startswith("bearer "):
        return None
    token = auth_header[7:].strip()
    if not token:
        return None
    try:
        from api.auth import decode_access_token

        payload = decode_access_token(token)
        if not isinstance(payload, dict):
            return None
        sub = payload.get("sub")
        if not sub:
            return None
        user_id = int(sub)
        exists = session.get(User, user_id)
        return int(exists.id) if exists is not None else None
    except Exception:
        return None


@router.post("/page-view")
async def track_page_view(
    request: Request,
    payload: Optional[PageViewPayload] = None,
    session: Session = Depends(get_session),
):
    # IP is used transiently by the in-memory rate limiter and daily hash, never persisted.
    rate_limit_for(request, "page_view", limit=60, window_sec=60)
    now_tehran = datetime.now(ZoneInfo("Asia/Tehran"))
    today = now_tehran.date()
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

    try:
        member_id = _try_resolve_member_id(request, session)
        client_ip = str(request.client.host if request.client else "")
        user_agent = str(request.headers.get("user-agent") or "")
        visitor_hash = build_daily_visitor_hash(
            visit_date_iso=today.isoformat(),
            client_ip=client_ip,
            user_agent=user_agent,
            user_id=member_id,
        )
        session.execute(
            text(
                """
                INSERT INTO site_traffic_visitor_daily (visit_date, visitor_hash, is_member, first_seen_at)
                VALUES (:visit_date, :visitor_hash, :is_member, :first_seen_at)
                ON CONFLICT (visit_date, visitor_hash) DO NOTHING
                """
            ),
            {
                "visit_date": today,
                "visitor_hash": visitor_hash,
                "is_member": bool(member_id is not None),
                "first_seen_at": now_tehran.replace(tzinfo=None),
            },
        )
        ref = payload.referrer if payload is not None else request.headers.get("referer")
        category, host = classify_traffic_source(ref)
        session.execute(
            text(
                """
                INSERT INTO site_traffic_source_daily (visit_date, source_category, source_host, visits)
                VALUES (:visit_date, :source_category, :source_host, 1)
                ON CONFLICT (visit_date, source_category, source_host)
                DO UPDATE SET visits = site_traffic_source_daily.visits + 1
                """
            ),
            {
                "visit_date": today,
                "source_category": category,
                "source_host": host,
            },
        )
    except Exception:
        # Never block page-view counting if extended analytics tables are unavailable.
        pass

    session.commit()
    return {"ok": True}
