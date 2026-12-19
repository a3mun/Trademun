"""Access-control tests for personal notification deletion."""

import secrets

import httpx
import pytest
from sqlmodel import Session, select

from api.auth import create_access_token
from api.database import engine
from api.main import app
from api.models import AppNotification, NotificationRead, User


@pytest.mark.anyio
async def test_user_can_delete_only_their_own_price_alert_notifications():
    suffix = secrets.token_hex(5)
    owner_phone = f"09{secrets.randbelow(1_000_000_000):09d}"
    other_phone = f"09{secrets.randbelow(1_000_000_000):09d}"
    owner_id = other_id = None
    personal_id = public_id = other_alert_id = None

    with Session(engine) as session:
        owner = User(phone=owner_phone)
        other = User(phone=other_phone)
        session.add(owner)
        session.add(other)
        session.commit()
        session.refresh(owner)
        session.refresh(other)
        owner_id, other_id = owner.id, other.id

        personal = AppNotification(
            user_id=owner.id,
            title="هشدار قیمت شخصی",
            body="قیمت به محدوده تعیین‌شده رسید.",
            kind="price_alert",
            severity="success",
            dedupe_key=f"test-personal:{suffix}",
        )
        public = AppNotification(
            user_id=None,
            title="اطلاعیه عمومی",
            body="اطلاعیه آزمایشی",
            kind="broadcast",
            severity="info",
        )
        other_alert = AppNotification(
            user_id=other.id,
            title="هشدار کاربر دیگر",
            body="این هشدار متعلق به کاربر دیگری است.",
            kind="price_alert",
            severity="success",
            dedupe_key=f"test-other:{suffix}",
        )
        session.add(personal)
        session.add(public)
        session.add(other_alert)
        session.commit()
        for row in (personal, public, other_alert):
            session.refresh(row)
        personal_id, public_id, other_alert_id = personal.id, public.id, other_alert.id
        session.add(NotificationRead(notification_id=personal.id, user_id=owner.id))
        session.commit()

    token = create_access_token(owner_phone)
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            deleted = await client.delete(
                f"/notifications/{personal_id}",
                headers={"Authorization": f"Bearer {token}"},
            )
            public_result = await client.delete(
                f"/notifications/{public_id}",
                headers={"Authorization": f"Bearer {token}"},
            )
            other_result = await client.delete(
                f"/notifications/{other_alert_id}",
                headers={"Authorization": f"Bearer {token}"},
            )

        assert deleted.status_code == 200
        assert deleted.json()["ok"] is True
        assert public_result.status_code == 404
        assert other_result.status_code == 404

        with Session(engine) as session:
            assert session.get(AppNotification, personal_id) is None
            assert session.get(AppNotification, public_id) is not None
            assert session.get(AppNotification, other_alert_id) is not None
            reads = session.exec(
                select(NotificationRead).where(NotificationRead.notification_id == personal_id)
            ).all()
            assert reads == []
    finally:
        with Session(engine) as session:
            for notification_id in (personal_id, public_id, other_alert_id):
                if notification_id is not None:
                    row = session.get(AppNotification, notification_id)
                    if row is not None:
                        for read in session.exec(
                            select(NotificationRead).where(
                                NotificationRead.notification_id == notification_id
                            )
                        ).all():
                            session.delete(read)
                        session.delete(row)
            for user_id in (owner_id, other_id):
                if user_id is not None:
                    user = session.get(User, user_id)
                    if user is not None:
                        session.delete(user)
            session.commit()
