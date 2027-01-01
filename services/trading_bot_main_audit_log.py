"""Structured, secret-redacting audit event builder for Main/Live trading flows.

Pure helper module with zero database writes and zero network calls. Sensitive
keys are redacted recursively so API keys, secrets, tokens, signatures, and
authorization headers can never leak into audit logs.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

MAIN_AUDIT_EVENT_TYPES = frozenset(
    {
        "gate_evaluated",
        "dry_run_previewed",
        "preflight_blocked",
        "entry_submitted_mock",
        "ambiguous_entry_halted",
        "entry_canceled_unfilled",
        "entry_remainder_open",
        "oco_plan_created",
        "oco_plan_revalidated",
        "oco_plan_revalidation_halted",
        "oco_leg_failed",
        "position_protected",
        "restart_recovered_ok",
        "restart_mismatch_halted",
        "manual_external_position_close_submitted",
        "manual_external_position_close_halted",
    }
)

_SENSITIVE_KEY_MARKERS = (
    "api_key",
    "secret",
    "private_key",
    "token",
    "signature",
    "password",
    "authorization",
    "cookie",
)

_MAX_STR_LEN = 256
_MAX_DEPTH = 6
REDACTED = "[REDACTED]"


class MainAuditLogError(ValueError):
    """Raised when an invalid audit event type is requested."""


def _is_sensitive_key(key: Any) -> bool:
    normalized = str(key or "").strip().lower().replace("-", "_")
    return any(marker in normalized for marker in _SENSITIVE_KEY_MARKERS)


def _cap_string(value: str, max_len: int = _MAX_STR_LEN) -> str:
    if len(value) <= max_len:
        return value
    return value[:max_len]


def _redact_value(value: Any, *, depth: int = 0) -> Any:
    if depth >= _MAX_DEPTH:
        return "[TRUNCATED]"
    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for k, v in value.items():
            key_str = _cap_string(str(k), 64)
            if _is_sensitive_key(k):
                cleaned[key_str] = REDACTED
            else:
                cleaned[key_str] = _redact_value(v, depth=depth + 1)
        return cleaned
    if isinstance(value, (list, tuple)):
        return [_redact_value(item, depth=depth + 1) for item in value]
    if isinstance(value, str):
        return _cap_string(value)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return _cap_string(str(value))


def build_main_audit_event(
    *,
    event_type: str,
    user_id: Any,
    symbol: str | None = None,
    status: str | None = None,
    blocker: str | None = None,
    metadata: dict[str, Any] | None = None,
    timestamp_iso: str | None = None,
) -> dict[str, Any]:
    """Validate and build a clean, secret-redacted Main/Live audit event."""
    normalized_event = str(event_type or "").strip()
    if normalized_event not in MAIN_AUDIT_EVENT_TYPES:
        raise MainAuditLogError(f"invalid_audit_event_type:{normalized_event or 'empty'}")

    normalized_user = _cap_string(str(user_id).strip(), 64) if user_id is not None else ""
    if not normalized_user:
        raise MainAuditLogError("invalid_audit_user_id")

    ts = (
        _cap_string(str(timestamp_iso).strip(), 64)
        if timestamp_iso is not None
        else datetime.now(timezone.utc).isoformat()
    )
    redacted_metadata = _redact_value(metadata) if isinstance(metadata, dict) else {}

    return {
        "event_type": normalized_event,
        "timestamp": ts,
        "user_id": normalized_user,
        "symbol": _cap_string(symbol.strip().upper(), 32) if isinstance(symbol, str) and symbol.strip() else None,
        "status": _cap_string(status.strip(), 64) if isinstance(status, str) and status.strip() else None,
        "blocker": _cap_string(blocker.strip(), 128) if isinstance(blocker, str) and blocker.strip() else None,
        "metadata": redacted_metadata,
    }
