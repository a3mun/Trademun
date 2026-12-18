"""Cross-process shared cache for market-only trading-bot analysis.

Cache entries contain public market analysis only. User direction filters, risk
sizing, account permissions, positions and execution decisions are applied after
the shared result is loaded.
"""
from __future__ import annotations

import hashlib
import json
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Iterator

from sqlalchemy import delete, text
from sqlmodel import Session, select

from api.models import TradingBotPaperEvent

_CACHE_EVENT_TYPE = "opportunity_shared_cache"
_CACHE_EVENT_PREFIX = "shared-opportunity-analysis:"
_CACHE_VERSION = 2
_TRANSIENT_ERROR_CACHE_TTL_SECONDS = 60
_LOCAL_LOCKS: dict[str, threading.Lock] = {}
_LOCAL_LOCKS_GUARD = threading.Lock()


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
        session.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": lock_id})
        yield
        return

    with _LOCAL_LOCKS_GUARD:
        lock = _LOCAL_LOCKS.setdefault(cache_key, threading.Lock())
    with lock:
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
    event_key = _CACHE_EVENT_PREFIX + cache_key

    with _shared_lock(session, cache_key):
        try:
            row = session.exec(
                select(TradingBotPaperEvent).where(
                    TradingBotPaperEvent.event_type == _CACHE_EVENT_TYPE,
                    TradingBotPaperEvent.event_key == event_key,
                ).order_by(TradingBotPaperEvent.id.desc()).limit(1)
            ).first()
            now = datetime.now(timezone.utc)
            if row is not None:
                try:
                    created_at = row.created_at
                    if created_at.tzinfo is None:
                        created_at = created_at.replace(tzinfo=timezone.utc)
                    age = (now - created_at).total_seconds()
                    envelope = json.loads(row.payload_json or "{}")
                    payload = envelope.get("payload") if isinstance(envelope, dict) else None
                    entry_ttl = ttl_seconds
                    if isinstance(payload, dict) and payload.get("analysis_errors"):
                        # Share transient failures briefly to prevent a retry storm,
                        # but never suppress a recovered analyzer for the full TTL.
                        entry_ttl = min(ttl_seconds, _TRANSIENT_ERROR_CACHE_TTL_SECONDS)
                    if (
                        0 <= age < entry_ttl
                        and isinstance(envelope, dict)
                        and envelope.get("cache_version") == _CACHE_VERSION
                        and envelope.get("cache_key") == cache_key
                        and isinstance(payload, dict)
                    ):
                        # Release the PostgreSQL advisory lock before caller-specific
                        # ranking and audit persistence.
                        session.commit()
                        return payload, True
                except (TypeError, ValueError, json.JSONDecodeError):
                    pass

            payload = compute()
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
            # Keep this cache-only event subtype bounded; user-visible audit events
            # and paper-position history are never pruned here.
            session.execute(
                delete(TradingBotPaperEvent).where(
                    TradingBotPaperEvent.event_type == _CACHE_EVENT_TYPE,
                    TradingBotPaperEvent.created_at < now - timedelta(days=1),
                    TradingBotPaperEvent.event_key != event_key,
                )
            )
            session.commit()
            return payload, False
        except BaseException:
            session.rollback()
            raise
