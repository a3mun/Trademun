"""Load Trademun's verified-signal benchmark without copying raw signal rows.

A local bot may read the production API's aggregate-only report over HTTPS.
If the remote source is unavailable, the local database remains a safe fallback.
"""
from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urlparse

import httpx
from sqlmodel import Session

from services.trading_bot_signal_analytics import load_recent_verified_signal_report

logger = logging.getLogger(__name__)


def _is_aggregate_report(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    meta = value.get("meta")
    overall = value.get("overall")
    groups = value.get("by")
    if not isinstance(meta, dict) or not isinstance(overall, dict) or not isinstance(groups, dict):
        return False
    try:
        sample_size = int(meta.get("sample_size") or 0)
        requested_size = int(meta.get("requested_sample_size") or 0)
    except (TypeError, ValueError):
        return False
    return (
        0 <= sample_size <= 500
        and 1 <= requested_size <= 500
        and meta.get("source") == "signals_log"
        and meta.get("scope") == "latest_closed_signals"
    )


def load_opportunity_signal_report(
    session: Session,
    *,
    remote_url: str = "",
    api_key: str = "",
) -> tuple[dict[str, Any], str]:
    """Return (aggregate report, source); never downloads individual signal records."""
    if remote_url and api_key:
        parsed = urlparse(remote_url)
        if parsed.scheme != "https" or not parsed.netloc:
            logger.warning("[TradingBot] Remote benchmark URL rejected; HTTPS is required")
        else:
            try:
                response = httpx.get(
                    remote_url,
                    headers={"Accept": "application/json", "X-API-Key": api_key},
                    timeout=httpx.Timeout(4.0, connect=2.0),
                    follow_redirects=False,
                )
                response.raise_for_status()
                payload = response.json()
                if not isinstance(payload, dict) or payload.get("ok") is not True:
                    raise ValueError("invalid_aggregate_benchmark_envelope")
                report = payload.get("report")
                if not _is_aggregate_report(report):
                    raise ValueError("invalid_aggregate_benchmark_payload")
                normalized = dict(report)
                normalized_meta = dict(report["meta"])
                normalized_meta["origin"] = "production_server"
                normalized["meta"] = normalized_meta
                return normalized, "production_server"
            except (httpx.HTTPError, ValueError, TypeError, KeyError):
                logger.warning(
                    "[TradingBot] Remote aggregate benchmark unavailable; using local report"
                )

    if remote_url and not api_key:
        logger.warning("[TradingBot] Remote benchmark key is not configured; using local report")

    local_report = load_recent_verified_signal_report(
        session,
        sample_size=500,
        min_group_samples=20,
    )
    return local_report, "local_database" if not remote_url else "local_fallback"
