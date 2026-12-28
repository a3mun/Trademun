"""Legacy module name; only the public V3 orderbook endpoint is exposed.

No API-key file, private authentication, trading, withdrawal, or transfer methods
are supported by this module.
"""
from __future__ import annotations

import logging
import re

import requests

logger = logging.getLogger(__name__)

NOBITEX_BASE = "https://apiv2.nobitex.ir"
TIMEOUT = 8
_SYMBOL_RE = re.compile(r"^[A-Z0-9]{5,24}$")


def fetch_full_orderbook(symbol: str):
    """Fetch a public V3 orderbook without credentials; fail closed on bad data."""
    normalized = str(symbol or "").strip().upper()
    if not _SYMBOL_RE.fullmatch(normalized):
        return None

    try:
        response = requests.get(
            f"{NOBITEX_BASE}/v3/orderbook/{normalized}",
            headers={"Accept": "application/json"},
            timeout=TIMEOUT,
            allow_redirects=False,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError, TypeError):
        logger.exception("Nobitex public V3 orderbook request failed")
        return None

    if not isinstance(payload, dict) or payload.get("status") != "ok":
        return None
    return payload
