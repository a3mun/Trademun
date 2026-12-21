"""Short-lived PostgreSQL-backed cache for public market analysis results.

The cache contains no user settings, account data, positions or execution state.
It is shared by API and Scheduler processes and uses an advisory transaction
lock so only one process computes a cold key at a time.
"""
from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Callable, Iterator

from sqlalchemy import delete, text
from sqlmodel import Session, select

from api.models import SharedAnalysisCacheEntry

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
    bind = session.get_bind()
    if bind.dialect.name == "postgresql":
        lock_id = int.from_bytes(
            hashlib.sha256(cache_key.encode("ascii")).digest()[:8],
            "big",
            signed=True,
        )
        session.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": lock_id})
        yield
        return

    from services.cache import key_lock

    with key_lock("shared-analysis-result:" + cache_key):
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
    key = _canonical_key(cache_key)

    with _analysis_lock(session, key):
        try:
            row = session.get(SharedAnalysisCacheEntry, key)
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
                            return payload, True
                    except (TypeError, ValueError, json.JSONDecodeError):
                        pass

            payload = compute()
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
                return payload, False

            if row is None:
                row = SharedAnalysisCacheEntry(
                    cache_key=key,
                    payload_json=serialized,
                    expires_at=now + timedelta(seconds=ttl_seconds),
                    updated_at=now,
                )
            else:
                row.payload_json = serialized
                row.expires_at = now + timedelta(seconds=ttl_seconds)
                row.updated_at = now
            session.add(row)
            # Cache rows are disposable; retain no expired history beyond one hour.
            session.execute(
                delete(SharedAnalysisCacheEntry).where(
                    SharedAnalysisCacheEntry.expires_at < now - timedelta(hours=1)
                )
            )
            session.commit()
            return payload, False
        except BaseException:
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
