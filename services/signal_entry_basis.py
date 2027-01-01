"""Shared checks for the price basis used by persisted signal outcomes."""
from __future__ import annotations

import json
from typing import Any


def has_verified_signal_entry_basis(row: Any) -> bool:
    """Whether a signal's stored price is the same reference used for its SL/TP.

    Crypto signals historically used the analysis reference directly. TSETMC
    can refresh the displayed price after calculating SL/TP, so old rows need
    an explicit marker before their price-based timeout return is trusted.
    """
    ticker = str(getattr(row, "ticker", "") or "")
    source = str(getattr(row, "source", "") or "").lower()
    is_tsetmc = source == "tsetmc" or any(not char.isascii() for char in ticker)
    if not is_tsetmc:
        return True
    try:
        raw_metadata = getattr(row, "execution_cost_json", None)
        metadata = raw_metadata if isinstance(raw_metadata, dict) else json.loads(raw_metadata or "{}")
        return isinstance(metadata, dict) and metadata.get("entry_price_basis") == "analysis_reference"
    except (TypeError, ValueError, json.JSONDecodeError):
        return False
