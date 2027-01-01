"""Shared row-locking primitives for Zibal callback and stale-payment reconciliation."""

from datetime import datetime
from typing import Optional

from sqlmodel import Session, select

from api.models import PaymentRequest


def lock_zibal_payments(
    session: Session,
    *,
    track_id: Optional[str] = None,
    created_before: Optional[datetime] = None,
    skip_locked: bool = False,
    multiple: bool = False,
):
    """Lock Zibal rows in the caller's transaction for callback/cleanup serialization."""
    statement = select(PaymentRequest).where(PaymentRequest.payment_method == "zibal")
    if track_id is not None:
        statement = statement.where(PaymentRequest.zibal_track_id == track_id)
    if created_before is not None:
        statement = (
            statement.where(PaymentRequest.status == "pending")
            .where(PaymentRequest.created_at < created_before)
        )
    if track_id is None and created_before is None:
        raise ValueError("zibal_payment_lock_requires_track_id_or_cutoff")
    result = session.exec(statement.with_for_update(skip_locked=skip_locked))
    return result.all() if multiple else result.first()


def lock_zibal_payment(session: Session, track_id: str) -> Optional[PaymentRequest]:
    """Lock one callback row by its unique Zibal track ID."""
    return lock_zibal_payments(session, track_id=track_id)


def lock_stale_zibal_payments(session: Session, created_before: datetime) -> list[PaymentRequest]:
    """Lock stale pending rows, skipping any row currently owned by a callback."""
    return lock_zibal_payments(
        session, created_before=created_before, skip_locked=True, multiple=True
    )
