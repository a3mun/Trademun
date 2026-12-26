"""Short-lived PostgreSQL-backed cache for public market analysis results.

The cache contains no user settings, account data, positions or execution state.
It is shared by API and Scheduler processes and uses a short-lived
PostgreSQL lease so only one process computes a cold key at a time without
holding a database transaction during the computation.
"""
from __future__ import annotations

import hashlib
import json
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Callable, Iterator

from sqlalchemy import delete
from sqlmodel import Session

from api.models import SharedAnalysisCacheEntry
from services.shared_analysis_lock import shared_analysis_lock

_CACHE_VERSION = 1
_MAX_TTL_SECONDS = 60


def _json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    item = getattr(value, "item", None)
    if callable(item):
        return item()
    raise TypeError(f"unsupported_shared_analysis_value:{type(value).__name__}")


def _canonical_key(value: str) -> str:
    return hashlib.sha256(str(value).encode("utf-8")).hexdigest()


@contextmanager
def _analysis_lock(session: Session, cache_key: str) -> Iterator[None]:
    with shared_analysis_lock(session, "market-analysis:" + cache_key):
        yield


def get_or_compute_analysis_result(
    session: Session,
    *,
    cache_key: str,
    compute: Callable[[], dict[str, Any]],
    ttl_seconds: int = 10,
) -> tuple[dict[str, Any], bool]:
    """Get a fresh shared result or compute it once across database processes."""
    if not isinstance(ttl_seconds, int) or not 1 <= ttl_seconds <= _MAX_TTL_SECONDS:
        raise ValueError("invalid_shared_analysis_result_ttl")
    from api.cache_metrics import record_shared_cache_access

    key = _canonical_key(cache_key)
    lock_started = time.perf_counter()
    metrics_recorded = False
    try:
        with _analysis_lock(session, key):
            lock_wait_ms = (time.perf_counter() - lock_started) * 1000
            lookup_started = time.perf_counter()
            row = session.get(SharedAnalysisCacheEntry, key)
            lookup_ms = (time.perf_counter() - lookup_started) * 1000
            payload_bytes = len(row.payload_json.encode("utf-8")) if row is not None else 0
            now = datetime.now(timezone.utc)
            if row is not None:
                expires_at = row.expires_at
                if expires_at.tzinfo is None:
                    expires_at = expires_at.replace(tzinfo=timezone.utc)
                if expires_at > now:
                    try:
                        envelope = json.loads(row.payload_json)
                        payload = envelope.get("payload") if isinstance(envelope, dict) else None
                        if (
                            isinstance(envelope, dict)
                            and envelope.get("cache_version") == _CACHE_VERSION
                            and envelope.get("cache_key") == key
                            and isinstance(payload, dict)
                        ):
                            session.commit()
                            record_shared_cache_access(
                                "multi_timeframe", outcome="hit",
                                lock_wait_ms=lock_wait_ms, lookup_ms=lookup_ms,
                                payload_bytes=payload_bytes,
                            )
                            metrics_recorded = True
                            return payload, True
                    except (TypeError, ValueError, json.JSONDecodeError):
                        pass

            # End the cache lookup transaction before exchange I/O or analysis.
            # The durable lease continues to serialize this key across processes.
            session.commit()
            compute_started = time.perf_counter()
            payload = compute()
            compute_ms = (time.perf_counter() - compute_started) * 1000
            if not isinstance(payload, dict):
                raise ValueError("shared_analysis_result_must_be_dict")
            try:
                serialized = json.dumps(
                    {
                        "cache_version": _CACHE_VERSION,
                        "cache_key": key,
                        "payload": payload,
                    },
                    default=_json_default,
                    allow_nan=False,
                    separators=(",", ":"),
                    sort_keys=True,
                )
            except (TypeError, ValueError):
                # Preserve analyzer availability if a future output adds an
                # unsupported object; simply skip caching that response.
                session.rollback()
                record_shared_cache_access(
                    "multi_timeframe", outcome="miss",
                    lock_wait_ms=lock_wait_ms, lookup_ms=lookup_ms,
                    compute_ms=compute_ms,
                )
                metrics_recorded = True
                return payload, False

            stored_at = datetime.now(timezone.utc)
            if row is None:
                row = SharedAnalysisCacheEntry(
                    cache_key=key,
                    payload_json=serialized,
                    expires_at=stored_at + timedelta(seconds=ttl_seconds),
                    updated_at=stored_at,
                )
            else:
                row.payload_json = serialized
                row.expires_at = stored_at + timedelta(seconds=ttl_seconds)
                row.updated_at = stored_at
            session.add(row)
            write_started = time.perf_counter()
            session.commit()
            write_ms = (time.perf_counter() - write_started) * 1000
            record_shared_cache_access(
                "multi_timeframe", outcome="miss",
                lock_wait_ms=lock_wait_ms, lookup_ms=lookup_ms,
                compute_ms=compute_ms, write_ms=write_ms,
                payload_bytes=len(serialized.encode("utf-8")),
            )
            metrics_recorded = True
            return payload, False
    except BaseException:
        if not metrics_recorded:
            record_shared_cache_access("multi_timeframe", outcome="error")
        session.rollback()
        raise



def cleanup_expired_shared_analysis_cache(
    session: Session,
    *,
    now: datetime | None = None,
) -> int:
    """Delete expired shared analysis rows; never touches live cache entries."""
    current = now or datetime.now(timezone.utc)
    result = session.execute(
        delete(SharedAnalysisCacheEntry).where(
            SharedAnalysisCacheEntry.expires_at <= current
        )
    )
    return int(result.rowcount or 0)
