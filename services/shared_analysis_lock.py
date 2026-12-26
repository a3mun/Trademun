"""Short-lived PostgreSQL lease locks for shared analysis single-flight.

Lease acquisition/release uses brief transactions. The protected computation
runs after commit, so no DB connection or transaction is held while waiting on
exchange APIs or CPU-heavy analysis.
"""
from __future__ import annotations

import hashlib
import secrets
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Iterator

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlmodel import Session

from api.models import SharedAnalysisLeaseLock

_SHARED_LOCK_LEASE_SECONDS = 600
_SHARED_LOCK_WAIT_TIMEOUT_SECONDS = 15.0


def _normalized_lock_key(value: str) -> str:
    return hashlib.sha256(str(value).encode("utf-8")).hexdigest()


def _try_acquire_postgres_lease(
    session: Session, cache_key: str, token: str, now: datetime
) -> bool:
    expires_at = now + timedelta(seconds=_SHARED_LOCK_LEASE_SECONDS)
    statement = (
        pg_insert(SharedAnalysisLeaseLock)
        .values(
            cache_key=cache_key,
            lock_token=token,
            expires_at=expires_at,
            updated_at=now,
        )
        .on_conflict_do_update(
            index_elements=[SharedAnalysisLeaseLock.cache_key],
            set_={
                "lock_token": token,
                "expires_at": expires_at,
                "updated_at": now,
            },
            where=SharedAnalysisLeaseLock.expires_at <= now,
        )
        .returning(SharedAnalysisLeaseLock.id)
    )
    try:
        acquired = session.execute(statement).scalar_one_or_none() is not None
        session.commit()
        return acquired
    except BaseException:
        session.rollback()
        raise


def _release_postgres_lease(session: Session, cache_key: str, token: str) -> None:
    now = datetime.now(timezone.utc)
    try:
        session.rollback()
        session.execute(
            update(SharedAnalysisLeaseLock)
            .where(
                SharedAnalysisLeaseLock.cache_key == cache_key,
                SharedAnalysisLeaseLock.lock_token == token,
            )
            .values(lock_token="", expires_at=now, updated_at=now)
        )
        session.commit()
    except Exception:
        session.rollback()
        # The lease expires automatically if the release transaction fails.


@contextmanager
def shared_analysis_lock(session: Session, lock_key: str) -> Iterator[None]:
    """Serialize a cache key across processes without holding a transaction."""
    bind = session.get_bind()
    if bind.dialect.name != "postgresql":
        from services.cache import key_lock

        with key_lock("shared-db-analysis:" + lock_key):
            yield
        return

    cache_key = _normalized_lock_key(lock_key)
    token = secrets.token_hex(16)
    deadline = time.monotonic() + _SHARED_LOCK_WAIT_TIMEOUT_SECONDS
    while True:
        if _try_acquire_postgres_lease(
            session, cache_key, token, datetime.now(timezone.utc)
        ):
            break
        if time.monotonic() >= deadline:
            raise TimeoutError("shared_analysis_lock_timeout")
        time.sleep(0.05)

    try:
        yield
    finally:
        _release_postgres_lease(session, cache_key, token)
