"""Cross-process shared cache for market-only trading-bot analysis.

Cache entries contain public market analysis only. User direction filters, risk
sizing, account permissions, positions and execution decisions are applied after
the shared result is loaded.
"""
from __future__ import annotations

import hashlib
import json
import logging
import secrets
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Iterator

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlmodel import Session, select

from api.models import TradingBotPaperEvent, TradingBotSharedAnalysisLock

logger = logging.getLogger(__name__)

_CACHE_EVENT_TYPE = "opportunity_shared_cache"
_CACHE_EVENT_PREFIX = "shared-opportunity-analysis:"
_CACHE_VERSION = 2
_TRANSIENT_ERROR_CACHE_TTL_SECONDS = 5
_SHARED_LOCK_WAIT_TIMEOUT_SECONDS = 15.0


def shared_analysis_cache_key(
    *,
    provider: str,
    market_type: str,
    symbols: list[str],
    timeframes: list[str] | tuple[str, ...],
    risk_profile: str,
    strategy: str,
) -> str:
    """Canonical key intentionally excludes user/session IDs and user filters."""
    config = {
        "version": _CACHE_VERSION,
        "provider": str(provider).lower(),
        "market_type": str(market_type).lower(),
        "symbols": sorted({str(item).upper() for item in symbols}),
        "timeframes": sorted({str(item) for item in timeframes}),
        "risk_profile": str(risk_profile).lower(),
        "strategy": str(strategy).lower(),
    }
    encoded = json.dumps(config, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


_SHARED_LOCK_LEASE_SECONDS = 600


def _try_acquire_postgres_lease(
    session: Session, cache_key: str, token: str, now: datetime
) -> bool:
    """Atomically acquire/renew an expired lease, then return the DB connection."""
    expires_at = now + timedelta(seconds=_SHARED_LOCK_LEASE_SECONDS)
    statement = (
        pg_insert(TradingBotSharedAnalysisLock)
        .values(
            cache_key=cache_key,
            lock_token=token,
            expires_at=expires_at,
            updated_at=now,
        )
        .on_conflict_do_update(
            index_elements=[TradingBotSharedAnalysisLock.cache_key],
            set_={
                "lock_token": token,
                "expires_at": expires_at,
                "updated_at": now,
            },
            where=TradingBotSharedAnalysisLock.expires_at <= now,
        )
        .returning(TradingBotSharedAnalysisLock.id)
    )
    try:
        acquired = session.execute(statement).scalar_one_or_none() is not None
        # The lease is durable; the transaction/connection is not needed while
        # market-data requests and CPU analysis are running.
        session.commit()
        return acquired
    except BaseException:
        session.rollback()
        raise


def _release_postgres_lease(session: Session, cache_key: str, token: str) -> None:
    """Release only the lease owned by this caller."""
    now = datetime.now(timezone.utc)
    try:
        # A failed cache write may have left the ORM session in a failed
        # transaction; clear it before attempting the independent lease release.
        session.rollback()
        session.execute(
            update(TradingBotSharedAnalysisLock)
            .where(
                TradingBotSharedAnalysisLock.cache_key == cache_key,
                TradingBotSharedAnalysisLock.lock_token == token,
            )
            .values(lock_token="", expires_at=now, updated_at=now)
        )
        session.commit()
    except Exception:
        session.rollback()
        logger.warning("shared_analysis_lock_release_failed cache_key=%s", cache_key)


@contextmanager
def _shared_lock(session: Session, cache_key: str) -> Iterator[None]:
    """Cross-process lease on PostgreSQL; thread lock fallback for SQLite tests."""
    bind = session.get_bind()
    if bind.dialect.name == "postgresql":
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
        return

    from services.cache import key_lock

    with key_lock("shared-analysis:" + cache_key):
        yield

def get_or_compute_shared_analysis(
    session: Session,
    *,
    user_id: int,
    session_id: int,
    cache_key: str,
    compute: Callable[[], dict[str, Any]],
    ttl_seconds: int = 60,
) -> tuple[dict[str, Any], bool]:
    """Return shared market analysis; only one concurrent process computes a key."""
    if not isinstance(ttl_seconds, int) or not 1 <= ttl_seconds <= 300:
        raise ValueError("invalid_shared_analysis_cache_ttl")
    from api.cache_metrics import record_shared_cache_access

    event_key = _CACHE_EVENT_PREFIX + cache_key
    lock_started = time.perf_counter()
    metrics_recorded = False
    try:
        with _shared_lock(session, cache_key):
            lock_wait_ms = (time.perf_counter() - lock_started) * 1000
            lookup_started = time.perf_counter()
            row = session.exec(
                select(TradingBotPaperEvent).where(
                    TradingBotPaperEvent.event_type == _CACHE_EVENT_TYPE,
                    TradingBotPaperEvent.event_key == event_key,
                ).order_by(TradingBotPaperEvent.id.desc()).limit(1)
            ).first()
            lookup_ms = (time.perf_counter() - lookup_started) * 1000
            payload_bytes = len((row.payload_json or "").encode("utf-8")) if row is not None else 0
            now = datetime.now(timezone.utc)
            if row is not None:
                try:
                    created_at = row.created_at
                    if created_at.tzinfo is None:
                        created_at = created_at.replace(tzinfo=timezone.utc)
                    age = (now - created_at).total_seconds()
                    if age < 0:
                        logger.debug(
                            "shared_analysis_cache_negative_age cache_key=%s age=%.3f",
                            cache_key,
                            age,
                        )
                    envelope = json.loads(row.payload_json or "{}")
                    payload = envelope.get("payload") if isinstance(envelope, dict) else None
                    entry_ttl = ttl_seconds
                    if isinstance(payload, dict) and payload.get("analysis_errors"):
                        entry_ttl = min(ttl_seconds, _TRANSIENT_ERROR_CACHE_TTL_SECONDS)
                    if (
                        0 <= age < entry_ttl
                        and isinstance(envelope, dict)
                        and envelope.get("cache_version") == _CACHE_VERSION
                        and envelope.get("cache_key") == cache_key
                        and isinstance(payload, dict)
                    ):
                        session.commit()
                        record_shared_cache_access(
                            "bot_opportunity", outcome="hit",
                            lock_wait_ms=lock_wait_ms, lookup_ms=lookup_ms,
                            payload_bytes=payload_bytes,
                        )
                        metrics_recorded = True
                        return payload, True
                except (TypeError, ValueError, json.JSONDecodeError):
                    pass

            # End the cache lookup transaction before invoking market-data or
            # CPU-heavy analysis. The lease row keeps single-flight ownership.
            session.commit()
            compute_started = time.perf_counter()
            payload = compute()
            compute_ms = (time.perf_counter() - compute_started) * 1000
            if not isinstance(payload, dict):
                raise ValueError("shared_analysis_payload_invalid")
            envelope = json.dumps(
                {"cache_version": _CACHE_VERSION, "cache_key": cache_key, "payload": payload},
                separators=(",", ":"),
                sort_keys=True,
            )
            if row is None:
                row = TradingBotPaperEvent(
                    user_id=user_id,
                    session_id=session_id,
                    position_id=None,
                    event_key=event_key,
                    event_type=_CACHE_EVENT_TYPE,
                    payload_json=envelope,
                    created_at=now,
                )
            else:
                row.payload_json = envelope
                row.created_at = now
            session.add(row)
            write_started = time.perf_counter()
            session.commit()
            write_ms = (time.perf_counter() - write_started) * 1000
            record_shared_cache_access(
                "bot_opportunity", outcome="miss",
                lock_wait_ms=lock_wait_ms, lookup_ms=lookup_ms,
                compute_ms=compute_ms, write_ms=write_ms,
                payload_bytes=len(envelope.encode("utf-8")),
            )
            metrics_recorded = True
            return payload, False
    except BaseException:
        if not metrics_recorded:
            record_shared_cache_access("bot_opportunity", outcome="error")
        session.rollback()
        raise
