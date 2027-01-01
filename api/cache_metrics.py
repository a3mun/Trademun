"""Low-overhead, process-local counters for shared-cache diagnostics.

Counters are aggregated and emitted at most once every five minutes. No cache
keys, user identifiers, payload contents, or per-request log records are kept.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict
from typing import Any

_LOCK = threading.Lock()
_WINDOW_SECONDS = 300.0
_window_started = time.monotonic()
_counters: dict[str, dict[str, float]] = defaultdict(lambda: {
    "lookups": 0.0,
    "hits": 0.0,
    "misses": 0.0,
    "errors": 0.0,
    "lock_wait_ms_total": 0.0,
    "lookup_ms_total": 0.0,
    "compute_ms_total": 0.0,
    "write_ms_total": 0.0,
    "payload_bytes_total": 0.0,
    "payload_bytes_max": 0.0,
})


def record_shared_cache_access(
    cache_name: str,
    *,
    outcome: str,
    lock_wait_ms: float = 0.0,
    lookup_ms: float = 0.0,
    compute_ms: float = 0.0,
    write_ms: float = 0.0,
    payload_bytes: int = 0,
) -> None:
    """Record aggregate timings and byte counts without retaining request data."""
    if outcome not in {"hit", "miss", "error"}:
        raise ValueError("invalid_shared_cache_outcome")
    with _LOCK:
        item = _counters[cache_name]
        item["lookups"] += 1
        item["hits" if outcome == "hit" else "misses" if outcome == "miss" else "errors"] += 1
        item["lock_wait_ms_total"] += max(0.0, float(lock_wait_ms))
        item["lookup_ms_total"] += max(0.0, float(lookup_ms))
        item["compute_ms_total"] += max(0.0, float(compute_ms))
        item["write_ms_total"] += max(0.0, float(write_ms))
        size = max(0, int(payload_bytes))
        item["payload_bytes_total"] += size
        item["payload_bytes_max"] = max(item["payload_bytes_max"], size)


def take_shared_cache_metrics_snapshot(
    *, now_monotonic: float | None = None,
) -> dict[str, dict[str, Any]] | None:
    """Return/reset one aggregate window no more frequently than every 5 minutes."""
    global _window_started
    current = time.monotonic() if now_monotonic is None else float(now_monotonic)
    with _LOCK:
        if current - _window_started < _WINDOW_SECONDS:
            return None
        _window_started = current
        if not _counters:
            return None
        snapshot: dict[str, dict[str, Any]] = {}
        for name, values in _counters.items():
            lookups = int(values["lookups"])
            if not lookups:
                continue
            hits = int(values["hits"])
            snapshot[name] = {
                "lookups": lookups,
                "hits": hits,
                "misses": int(values["misses"]),
                "errors": int(values["errors"]),
                "hit_rate_pct": round(100.0 * hits / lookups, 1),
                "avg_lock_wait_ms": round(values["lock_wait_ms_total"] / lookups, 2),
                "avg_lookup_ms": round(values["lookup_ms_total"] / lookups, 2),
                "avg_compute_ms": round(values["compute_ms_total"] / max(1, int(values["misses"])), 2),
                "avg_write_ms": round(values["write_ms_total"] / max(1, int(values["misses"])), 2),
                "avg_payload_bytes": round(values["payload_bytes_total"] / lookups),
                "max_payload_bytes": int(values["payload_bytes_max"]),
            }
        _counters.clear()
        return snapshot or None
