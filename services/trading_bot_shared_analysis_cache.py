"""Cross-process shared cache for market-only trading-bot analysis.

Cache entries contain public market analysis only. User direction filters, risk
sizing, account permissions, positions and execution decisions are applied after
the shared result is loaded.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Callable, Iterator

from sqlalchemy import text
from sqlmodel import Session, select

from api.models import TradingBotPaperEvent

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


@contextmanager
def _shared_lock(session: Session, cache_key: str) -> Iterator[None]:
    """PostgreSQL advisory transaction lock; thread lock is SQLite test fallback."""
    bind = session.get_bind()
    if bind.dialect.name == "postgresql":
        lock_id = int.from_bytes(hashlib.sha256(cache_key.encode("ascii")).digest()[:8], "big", signed=True)
        # Do not block inside pg_advisory_xact_lock: every blocked request would
        # keep a SQLAlchemy connection checked out for the full compute duration.
        # A failed try is rolled back before polling again, returning that
        # connection to the pool. The winning transaction retains the lock until
        # the cache read/write commits or rolls back.
        deadline = time.monotonic() + _SHARED_LOCK_WAIT_TIMEOUT_SECONDS
        while True:
            acquired = bool(
                session.execute(
                    text("SELECT pg_try_advisory_xact_lock(:lock_id)"),
                    {"lock_id": lock_id},
                ).scalar_one()
            )
            if acquired:
                yield
                return
            session.rollback()
            if time.monotonic() >= deadline:
                raise TimeoutError("shared_analysis_lock_timeout")
            time.sleep(0.05)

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
                            payload_bytes=len((row.payload_json or "").encode("utf-8")),
                        )
                        metrics_recorded = True
                        return payload, True
                except (TypeError, ValueError, json.JSONDecodeError):
                    pass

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
