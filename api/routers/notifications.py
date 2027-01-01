"""مرکز اعلان کاربر و پیام‌های عمومی مدیر."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from api.auth import get_current_user, require_admin
from api.database import get_session
from api.deps import rate_limit_for
from api.models import AppNotification, NotificationRead, User

router = APIRouter(tags=["Notifications"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PriceAlertEvent(BaseModel):
    alert_id: str = Field(min_length=1, max_length=120)
    ticker: str = Field(min_length=1, max_length=40)
    ticker_name: str = Field(default="", max_length=120)
    source: str = Field(min_length=1, max_length=40)
    condition: Literal["above", "below"]
    target_price: float = Field(gt=0)
    triggered_price: float = Field(gt=0)


class PriceAlertEvents(BaseModel):
    items: list[PriceAlertEvent] = Field(min_length=1, max_length=200)


class BroadcastCreate(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    body: str = Field(min_length=3, max_length=4000)
    severity: Literal["info", "important", "critical"] = "info"
    expires_at: Optional[datetime] = None


class BroadcastUpdate(BaseModel):
    is_active: bool


@router.get("/notifications")
def list_notifications(limit: int = 50, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    limit = max(1, min(int(limit), 100))
    now = _utcnow()
    rows = session.exec(
        select(AppNotification)
        .where(AppNotification.is_active.is_(True))
        .where(or_(AppNotification.user_id == user.id, AppNotification.user_id.is_(None)))
        .where(or_(AppNotification.expires_at.is_(None), AppNotification.expires_at > now))
        .order_by(AppNotification.created_at.desc(), AppNotification.id.desc())
        .limit(limit)
    ).all()
    ids = [row.id for row in rows if row.id is not None]
    read_rows = session.exec(select(NotificationRead).where(
        NotificationRead.user_id == user.id,
        NotificationRead.notification_id.in_(ids),
    )).all() if ids else []
    read_map = {row.notification_id: row.read_at for row in read_rows}
    items = []
    for row in rows:
        payload = {}
        if row.payload_json:
            try:
                payload = json.loads(row.payload_json)
            except (TypeError, ValueError):
                payload = {}
        read_at = read_map.get(row.id)
        items.append({
            "id": row.id, "title": row.title, "body": row.body,
            "kind": row.kind, "severity": row.severity, "payload": payload,
            "created_at": row.created_at, "is_read": read_at is not None, "read_at": read_at,
        })
    return {"ok": True, "items": items, "unread_count": sum(1 for item in items if not item["is_read"])}


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(notification_id: int, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    row = session.get(AppNotification, notification_id)
    if not row or (row.user_id is not None and row.user_id != user.id):
        raise HTTPException(status_code=404, detail="اعلان پیدا نشد")
    existing = session.exec(select(NotificationRead).where(
        NotificationRead.notification_id == notification_id,
        NotificationRead.user_id == user.id,
    )).first()
    if not existing:
        session.add(NotificationRead(notification_id=notification_id, user_id=user.id))
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
    return {"ok": True, "notification_id": notification_id}


@router.delete("/notifications/{notification_id}")
def delete_personal_notification(
    notification_id: int,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """کاربر فقط می‌تواند هشدار قیمت شخصی خودش را حذف کند."""
    row = session.get(AppNotification, notification_id)
    if row is None or row.user_id != user.id or row.kind != "price_alert":
        raise HTTPException(status_code=404, detail="هشدار شخصی پیدا نشد")
    read_rows = session.exec(
        select(NotificationRead).where(NotificationRead.notification_id == notification_id)
    ).all()
    for read_row in read_rows:
        session.delete(read_row)
    session.delete(row)
    session.commit()
    return {"ok": True, "notification_id": notification_id}


@router.post("/notifications/read-all")
def mark_all_notifications_read(user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    now = _utcnow()
    ids = session.exec(
        select(AppNotification.id)
        .where(AppNotification.is_active.is_(True))
        .where(or_(AppNotification.user_id == user.id, AppNotification.user_id.is_(None)))
        .where(or_(AppNotification.expires_at.is_(None), AppNotification.expires_at > now))
        .limit(1000)
    ).all()
    if not ids:
        return {"ok": True, "marked": 0}
    existing = session.exec(select(NotificationRead.notification_id).where(
        NotificationRead.user_id == user.id,
        NotificationRead.notification_id.in_(ids),
    )).all()
    known = set(existing)
    count = 0
    for notification_id in ids:
        if notification_id not in known:
            session.add(NotificationRead(notification_id=notification_id, user_id=user.id))
            count += 1
    if count:
        session.commit()
    return {"ok": True, "marked": count}


@router.post("/notifications/price-alert")
def persist_price_alert(event: PriceAlertEvent, request: Request, user: User = Depends(get_current_user), session: Session = Depends(get_session)):
    if not user.is_admin:
        rate_limit_for(request, "notification_price_alert", limit=60, window_sec=3600)
    dedupe_key = "price-alert:" + str(user.id) + ":" + event.alert_id
    existing = session.exec(select(AppNotification).where(AppNotification.dedupe_key == dedupe_key)).first()
    if existing:
        return {"ok": True, "id": existing.id, "duplicate": True}
    direction = "بالاتر از" if event.condition == "above" else "پایین‌تر از"
    symbol_name = event.ticker_name.strip() or event.ticker
    body = f"{symbol_name}: قیمت به {event.triggered_price:,.8g} رسید (شرط ثبت‌شده: {direction} {event.target_price:,.8g})."
    row = AppNotification(
        user_id=user.id, title="هشدار قیمت فعال شد", body=body,
        kind="price_alert", severity="success", dedupe_key=dedupe_key,
        payload_json=json.dumps({
            "ticker": event.ticker, "ticker_name": symbol_name, "source": event.source,
            "condition": event.condition, "target_price": event.target_price,
            "triggered_price": event.triggered_price, "alert_id": event.alert_id,
        }, ensure_ascii=False),
    )
    session.add(row)
    try:
        session.commit()
        session.refresh(row)
    except IntegrityError:
        session.rollback()
        row = session.exec(select(AppNotification).where(AppNotification.dedupe_key == dedupe_key)).first()
    return {"ok": True, "id": row.id if row else None, "duplicate": False}


@router.post("/notifications/price-alerts/batch")
def persist_price_alerts_batch(
    payload: PriceAlertEvents,
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """ثبت گروهی هشدارهای فعال‌شده؛ مدیر محدودیت تعداد ندارد."""
    if not user.is_admin:
        rate_limit_for(request, "notification_price_alert", limit=60, window_sec=3600)

    dedupe_keys = ["price-alert:" + str(user.id) + ":" + event.alert_id for event in payload.items]
    existing_rows = session.exec(
        select(AppNotification).where(AppNotification.dedupe_key.in_(dedupe_keys))
    ).all()
    existing_by_key = {row.dedupe_key: row for row in existing_rows}
    created_rows: list[tuple[str, AppNotification]] = []
    response_by_alert: dict[str, dict] = {}

    for event, dedupe_key in zip(payload.items, dedupe_keys):
        existing = existing_by_key.get(dedupe_key)
        if existing:
            response_by_alert[event.alert_id] = {"alert_id": event.alert_id, "id": existing.id, "duplicate": True}
            continue
        direction = "بالاتر از" if event.condition == "above" else "پایین‌تر از"
        symbol_name = event.ticker_name.strip() or event.ticker
        row = AppNotification(
            user_id=user.id,
            title="هشدار قیمت فعال شد",
            body=f"{symbol_name}: قیمت به {event.triggered_price:,.8g} رسید (شرط ثبت‌شده: {direction} {event.target_price:,.8g}).",
            kind="price_alert",
            severity="success",
            dedupe_key=dedupe_key,
            payload_json=json.dumps({
                "ticker": event.ticker, "ticker_name": symbol_name, "source": event.source,
                "condition": event.condition, "target_price": event.target_price,
                "triggered_price": event.triggered_price, "alert_id": event.alert_id,
            }, ensure_ascii=False),
        )
        session.add(row)
        created_rows.append((event.alert_id, row))

    try:
        if created_rows:
            session.commit()
            for _, row in created_rows:
                session.refresh(row)
    except IntegrityError:
        session.rollback()
        existing_rows = session.exec(
            select(AppNotification).where(AppNotification.dedupe_key.in_(dedupe_keys))
        ).all()
        existing_by_key = {row.dedupe_key: row for row in existing_rows}
        created_rows = []

    for event, dedupe_key in zip(payload.items, dedupe_keys):
        existing = existing_by_key.get(dedupe_key)
        if existing:
            response_by_alert[event.alert_id] = {"alert_id": event.alert_id, "id": existing.id, "duplicate": True}
        else:
            for alert_id, created in created_rows:
                if alert_id == event.alert_id:
                    response_by_alert[event.alert_id] = {"alert_id": alert_id, "id": created.id, "duplicate": False}
                    break

    return {"ok": True, "items": list(response_by_alert.values())}


@router.get("/admin/notifications/broadcasts")
def list_broadcasts(admin: User = Depends(require_admin), session: Session = Depends(get_session)):
    rows = session.exec(select(AppNotification).where(
        AppNotification.kind == "broadcast"
    ).order_by(AppNotification.created_at.desc(), AppNotification.id.desc()).limit(100)).all()
    read_counts = {}
    if rows:
        ids = [row.id for row in rows if row.id is not None]
        grouped = session.exec(
            select(NotificationRead.notification_id, func.count(NotificationRead.id))
            .where(NotificationRead.notification_id.in_(ids))
            .group_by(NotificationRead.notification_id)
        ).all()
        read_counts = {notification_id: int(count) for notification_id, count in grouped}
    recipients = int(session.exec(select(func.count(User.id)).where(User.is_active.is_(True))).one() or 0)
    return {"ok": True, "items": [{
        "id": row.id, "title": row.title, "body": row.body, "severity": row.severity,
        "is_active": row.is_active, "created_at": row.created_at,
        "read_count": read_counts.get(row.id, 0), "recipients_count": recipients,
    } for row in rows]}


@router.post("/admin/notifications/broadcasts")
def create_broadcast(payload: BroadcastCreate, admin: User = Depends(require_admin), session: Session = Depends(get_session)):
    title = payload.title.strip()
    body = payload.body.strip()
    if len(title) < 3 or len(body) < 3:
        raise HTTPException(status_code=422, detail="عنوان و متن پیام باید حداقل سه نویسه داشته باشند")
    row = AppNotification(
        user_id=None, title=title, body=body,
        kind="broadcast", severity=payload.severity, created_by_user_id=admin.id,
        expires_at=payload.expires_at, is_active=True,
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return {"ok": True, "id": row.id, "message": "پیام عمومی منتشر شد"}


@router.patch("/admin/notifications/broadcasts/{notification_id}")
def update_broadcast(notification_id: int, payload: BroadcastUpdate, admin: User = Depends(require_admin), session: Session = Depends(get_session)):
    row = session.get(AppNotification, notification_id)
    if not row or row.kind != "broadcast":
        raise HTTPException(status_code=404, detail="پیام عمومی پیدا نشد")
    row.is_active = payload.is_active
    session.add(row)
    session.commit()
    return {"ok": True, "is_active": row.is_active}

@router.delete("/admin/notifications/broadcasts/{notification_id}")
def delete_broadcast(
    notification_id: int,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
):
    """حذف پیام عمومی توسط ادمین همراه با پاک‌سازی وضعیت‌های خوانده‌شدن."""
    row = session.get(AppNotification, notification_id)
    if not row or row.kind != "broadcast":
        raise HTTPException(status_code=404, detail="پیام عمومی پیدا نشد")
    read_rows = session.exec(
        select(NotificationRead).where(NotificationRead.notification_id == notification_id)
    ).all()
    for read_row in read_rows:
        session.delete(read_row)
    session.delete(row)
    session.commit()
    return {"ok": True, "notification_id": notification_id}
