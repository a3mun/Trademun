from datetime import datetime, timedelta, timezone
import os
from uuid import uuid4

import pytest
from sqlmodel import Session, SQLModel, create_engine, select

from api.models import PaymentRequest, User
from services.payment_locking import lock_stale_zibal_payments, lock_zibal_payment


def test_postgres_callback_and_cleanup_share_payment_row_lock():
    database_url = os.getenv("TRADING_BOT_PAYMENT_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("PostgreSQL payment integration URL is not configured")

    engine = create_engine(database_url, pool_size=3, max_overflow=0, pool_timeout=5)
    SQLModel.metadata.create_all(engine)
    user_id = None
    payment_id = None
    track_id = f"ci-zibal-lock-{uuid4().hex}"
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=15)

    try:
        with Session(engine) as seed:
            user = User(phone=f"ci-zibal-{uuid4().hex}")
            seed.add(user)
            seed.commit()
            seed.refresh(user)
            user_id = user.id
            payment = PaymentRequest(
                user_id=user_id, amount=100_000, plan="pro", payment_method="zibal",
                status="pending", zibal_track_id=track_id,
                created_at=datetime.now(timezone.utc) - timedelta(minutes=30),
            )
            seed.add(payment)
            seed.commit()
            seed.refresh(payment)
            payment_id = payment.id

        with Session(engine, expire_on_commit=False) as callback_session:
            callback_row = lock_zibal_payment(callback_session, track_id)
            assert callback_row is not None and callback_row.id == payment_id
            assert callback_row.status == "pending"

            # The callback owns the row lock; cleanup must skip, not duplicate,
            # the same payment verification/activation while the callback is active.
            with Session(engine) as cleanup_session:
                assert lock_stale_zibal_payments(cleanup_session, cutoff) == []
                cleanup_session.rollback()

            callback_row.status = "approved"
            callback_row.zibal_ref_id = "CI-REF"
            callback_session.add(callback_row)
            callback_session.commit()

        with Session(engine) as cleanup_session:
            assert lock_stale_zibal_payments(cleanup_session, cutoff) == []
            cleanup_session.rollback()

        with Session(engine) as verify_session:
            persisted = verify_session.get(PaymentRequest, payment_id)
            assert persisted is not None
            assert persisted.status == "approved"
            assert persisted.zibal_ref_id == "CI-REF"
    finally:
        if user_id is not None:
            with Session(engine) as cleanup_session:
                for row_id in cleanup_session.exec(
                    select(PaymentRequest.id).where(PaymentRequest.user_id == user_id)
                ).all():
                    row = cleanup_session.get(PaymentRequest, row_id)
                    if row is not None:
                        cleanup_session.delete(row)
                user = cleanup_session.get(User, user_id)
                if user is not None:
                    cleanup_session.delete(user)
                cleanup_session.commit()
        engine.dispose()
