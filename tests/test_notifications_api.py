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

@pytest.mark.anyio
async def test_non_admin_cannot_delete_broadcast_notification():
    user_phone = f"09{secrets.randbelow(1_000_000_000):09d}"
    user_id = None
    broadcast_id = None

    with Session(engine) as session:
        user = User(phone=user_phone, is_admin=False)
        session.add(user)
        session.commit()
        session.refresh(user)
        user_id = user.id

        broadcast = AppNotification(
            user_id=None,
            title="اطلاعیه عمومی آزمایشی",
            body="این اطلاعیه نباید توسط کاربر عادی حذف شود.",
            kind="broadcast",
            severity="info",
        )
        session.add(broadcast)
        session.commit()
        session.refresh(broadcast)
        broadcast_id = broadcast.id

    token = create_access_token(user_phone)
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            result = await client.delete(
                f"/admin/notifications/broadcasts/{broadcast_id}",
                headers={"Authorization": f"Bearer {token}"},
            )

        assert result.status_code == 403
        with Session(engine) as session:
            assert session.get(AppNotification, broadcast_id) is not None
    finally:
        with Session(engine) as session:
            if broadcast_id is not None:
                row = session.get(AppNotification, broadcast_id)
                if row is not None:
                    session.delete(row)
            if user_id is not None:
                user = session.get(User, user_id)
                if user is not None:
                    session.delete(user)
            session.commit()


@pytest.mark.anyio
async def test_admin_can_delete_broadcast_and_cleans_up_reads():
    suffix = secrets.token_hex(5)
    admin_phone = f"09{secrets.randbelow(1_000_000_000):09d}"
    reader_phone = f"09{secrets.randbelow(1_000_000_000):09d}"
    admin_id = reader_id = None
    broadcast_id = other_broadcast_id = personal_id = None

    with Session(engine) as session:
        admin = User(phone=admin_phone, is_admin=True)
        reader = User(phone=reader_phone, is_admin=False)
        session.add(admin)
        session.add(reader)
        session.commit()
        session.refresh(admin)
        session.refresh(reader)
        admin_id, reader_id = admin.id, reader.id

        broadcast = AppNotification(
            user_id=None,
            title="اطلاعیه قابل حذف",
            body="این اطلاعیه توسط ادمین حذف می‌شود.",
            kind="broadcast",
            severity="info",
        )
        other_broadcast = AppNotification(
            user_id=None,
            title="اطلاعیه باقی‌مانده",
            body="این اطلاعیه نباید حذف شود.",
            kind="broadcast",
            severity="info",
        )
        personal = AppNotification(
            user_id=reader.id,
            title="هشدار قیمت شخصی",
            body="این هشدار باید حفظ شود.",
            kind="price_alert",
            severity="success",
            dedupe_key=f"test-admin-delete-preserve:{suffix}",
        )
        session.add(broadcast)
        session.add(other_broadcast)
        session.add(personal)
        session.commit()
        for row in (broadcast, other_broadcast, personal):
            session.refresh(row)
        broadcast_id, other_broadcast_id, personal_id = (
            broadcast.id,
            other_broadcast.id,
            personal.id,
        )
        session.add(NotificationRead(notification_id=broadcast.id, user_id=reader.id))
        session.add(NotificationRead(notification_id=other_broadcast.id, user_id=reader.id))
        session.commit()

    token = create_access_token(admin_phone)
    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            deleted = await client.delete(
                f"/admin/notifications/broadcasts/{broadcast_id}",
                headers={"Authorization": f"Bearer {token}"},
            )

        assert deleted.status_code == 200
        assert deleted.json()["ok"] is True

        with Session(engine) as session:
            assert session.get(AppNotification, broadcast_id) is None
            assert session.exec(
                select(NotificationRead).where(NotificationRead.notification_id == broadcast_id)
            ).all() == []
            assert session.get(AppNotification, other_broadcast_id) is not None
            assert session.get(AppNotification, personal_id) is not None
            assert len(
                session.exec(
                    select(NotificationRead).where(
                        NotificationRead.notification_id == other_broadcast_id
                    )
                ).all()
            ) == 1
    finally:
        with Session(engine) as session:
            for notification_id in (broadcast_id, other_broadcast_id, personal_id):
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
            for user_id in (admin_id, reader_id):
                if user_id is not None:
                    user = session.get(User, user_id)
                    if user is not None:
                        session.delete(user)
            session.commit()
