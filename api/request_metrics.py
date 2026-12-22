"""Bounded process-local request metrics helpers."""
from __future__ import annotations

import time
from collections import OrderedDict

LAST_SEEN_WRITE_INTERVAL_SECONDS = 60.0
LAST_SEEN_CACHE_MAX_ENTRIES = 10000
_last_seen_write_at: OrderedDict[str, float] = OrderedDict()


def should_persist_last_seen(subject: str, *, now: float | None = None) -> bool:
    """Allow at most one last-seen DB write per subject per minute per process."""
    current = time.monotonic() if now is None else now
    previous = _last_seen_write_at.get(subject)
    if previous is not None and current - previous < LAST_SEEN_WRITE_INTERVAL_SECONDS:
        _last_seen_write_at.move_to_end(subject)
        return False
    _last_seen_write_at[subject] = current
    _last_seen_write_at.move_to_end(subject)
    while len(_last_seen_write_at) > LAST_SEEN_CACHE_MAX_ENTRIES:
        _last_seen_write_at.popitem(last=False)
    return True
