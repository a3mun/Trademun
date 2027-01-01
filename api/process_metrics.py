"""Portable, dependency-free process memory diagnostics for Linux containers."""
from __future__ import annotations

from pathlib import Path


def read_process_rss_bytes(status_path: str | Path = "/proc/self/status") -> int | None:
    """Read resident set size from procfs; return None when procfs is unavailable."""
    try:
        for line in Path(status_path).read_text(encoding="ascii").splitlines():
            if not line.startswith("VmRSS:"):
                continue
            parts = line.split()
            if len(parts) < 3 or parts[2] != "kB":
                return None
            value = int(parts[1])
            return value * 1024 if value >= 0 else None
    except (OSError, UnicodeError, ValueError):
        return None
    return None
