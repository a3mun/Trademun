"""User-scoped Nobitex credential lifecycle; secrets never leave this service."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from sqlmodel import Session, select

from api.models import TradingBotCredential
from services.nobitex_api_key_client import NobitexApiKeyClient, NobitexApiKeyError
from services.trading_bot_credential_crypto import encrypt_private_key, decrypt_private_key


ALLOWED_STORED_PERMISSIONS = frozenset({"READ", "WALLET_TRANSFER"})


class TradingBotCredentialError(RuntimeError):
    """Safe error code for credential lifecycle operations."""


def _normalize_permissions(permissions: Any) -> list[str]:
    if not isinstance(permissions, (list, tuple, set)):
        raise TradingBotCredentialError("invalid_permissions")
    normalized = sorted({str(item).strip().upper() for item in permissions})
    if "READ" not in normalized:
        raise TradingBotCredentialError("read_permission_required")
    if not set(normalized).issubset(ALLOWED_STORED_PERMISSIONS):
        raise TradingBotCredentialError("unsupported_permission_requested")
    return normalized


def _now() -> datetime:
    return datetime.now(timezone.utc)


def credential_status(row: TradingBotCredential | None) -> dict[str, Any]:
    """Public projection only; never returns ciphertext or any key material."""
    if row is None:
        return {"connected": False, "provider": "nobitex", "status": "not_connected"}
    permissions: list[str] = []
    try:
        decoded = json.loads(row.permissions_json or "[]")
        if isinstance(decoded, list):
            permissions = [
                item for item in decoded
                if isinstance(item, str) and item in ALLOWED_STORED_PERMISSIONS
            ]
    except (TypeError, ValueError):
        permissions = []
    public_key = row.public_key or ""
    return {
        "connected": row.status == "active",
        "provider": row.provider,
        "status": row.status,
        "public_key_masked": f"…{public_key[-4:]}" if public_key else None,
        "key_fingerprint": row.key_fingerprint,
        "permissions": permissions,
        "last_verified_at": row.last_verified_at.isoformat() if row.last_verified_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def register_nobitex_credential(
    session: Session,
    *,
    user_id: int,
    public_key: str,
    private_key: str,
    permissions: Any,
    client_factory=NobitexApiKeyClient,
) -> dict[str, Any]:
    """Verify a READ-only probe before encrypting and saving the user's key."""
    if isinstance(user_id, bool) or not isinstance(user_id, int) or user_id <= 0:
        raise TradingBotCredentialError("invalid_user")
    public_key = str(public_key or "").strip()
    if not 4 <= len(public_key) <= 512:
        raise TradingBotCredentialError("invalid_public_key")
    if not isinstance(private_key, str) or not private_key:
        raise TradingBotCredentialError("private_key_required")
    normalized_permissions = _normalize_permissions(permissions)
    # Nobitex's API-key permission list has no documented WALLET_TRANSFER
    # scope. Until the exchange confirms the supported auth model for
    # /wallets/transfer, accept READ only and keep internal transfers gated.
    if normalized_permissions != ["READ"]:
        raise TradingBotCredentialError("unsupported_permission_requested")

    try:
        client = client_factory(
            public_key,
            private_key,
            granted_permissions=normalized_permissions,
        )
        client.get_profile()
    except NobitexApiKeyError as exc:
        raise TradingBotCredentialError(str(exc)) from None
    except Exception:
        raise TradingBotCredentialError("nobitex_key_verification_failed") from None

    encrypted = encrypt_private_key(
        private_key, user_id=user_id, provider="nobitex"
    )
    fingerprint = hashlib.sha256(public_key.encode("utf-8")).hexdigest()
    now = _now()
    row = session.exec(
        select(TradingBotCredential)
        .where(TradingBotCredential.user_id == user_id)
        .where(TradingBotCredential.provider == "nobitex")
    ).first()
    if row is None:
        row = TradingBotCredential(
            user_id=user_id,
            provider="nobitex",
            public_key=public_key,
            encrypted_private_key=encrypted,
            key_fingerprint=fingerprint,
            permissions_json=json.dumps(normalized_permissions),
            status="active",
            last_verified_at=now,
            created_at=now,
            updated_at=now,
            revoked_at=None,
        )
    else:
        row.public_key = public_key
        row.encrypted_private_key = encrypted
        row.key_fingerprint = fingerprint
        row.permissions_json = json.dumps(normalized_permissions)
        row.status = "active"
        row.last_verified_at = now
        row.updated_at = now
        row.revoked_at = None
    session.add(row)
    session.commit()
    session.refresh(row)
    return credential_status(row)


def get_nobitex_credential(
    session: Session, *, user_id: int
) -> TradingBotCredential | None:
    return session.exec(
        select(TradingBotCredential)
        .where(TradingBotCredential.user_id == user_id)
        .where(TradingBotCredential.provider == "nobitex")
    ).first()


def build_nobitex_client_for_user(
    session: Session, *, user_id: int, client_factory=NobitexApiKeyClient
) -> NobitexApiKeyClient:
    row = get_nobitex_credential(session, user_id=user_id)
    if row is None or row.status != "active":
        raise TradingBotCredentialError("nobitex_not_connected")
    try:
        permissions = _normalize_permissions(json.loads(row.permissions_json or "[]"))
        private_key = decrypt_private_key(
            row.encrypted_private_key, user_id=user_id, provider="nobitex"
        )
        return client_factory(
            row.public_key,
            private_key,
            granted_permissions=permissions,
        )
    except TradingBotCredentialError:
        raise
    except Exception:
        raise TradingBotCredentialError("nobitex_credential_unavailable") from None


def revoke_nobitex_credential(
    session: Session, *, user_id: int
) -> dict[str, Any]:
    row = get_nobitex_credential(session, user_id=user_id)
    if row is None:
        return {"connected": False, "provider": "nobitex", "status": "not_connected"}
    row.status = "revoked"
    row.public_key = ""
    row.encrypted_private_key = ""
    row.permissions_json = "[]"
    row.revoked_at = _now()
    row.updated_at = row.revoked_at
    session.add(row)
    session.commit()
    session.refresh(row)
    return credential_status(row)


def mark_nobitex_verified(session: Session, *, user_id: int) -> None:
    row = get_nobitex_credential(session, user_id=user_id)
    if row is None or row.status != "active":
        raise TradingBotCredentialError("nobitex_not_connected")
    row.last_verified_at = _now()
    row.updated_at = row.last_verified_at
    session.add(row)
    session.commit()
