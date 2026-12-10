"""Authenticated user endpoints for secure Nobitex connection management."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlmodel import Session

from api.auth import get_current_user
from api.database import get_session
from api.deps import rate_limit, rate_limit_for
from api.models import User
from services.nobitex_api_key_client import NobitexApiKeyError
from services.trading_bot_credential_crypto import CredentialEncryptionError
from services.trading_bot_credentials import (
    TradingBotCredentialError,
    build_nobitex_client_for_user,
    credential_status,
    get_nobitex_credential,
    mark_nobitex_verified,
    register_nobitex_credential,
    revoke_nobitex_credential,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/trading-bot", tags=["Trading Bot"])


class NobitexConnectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    public_key: str = Field(min_length=4, max_length=512)
    private_key: SecretStr
    permissions: list[str] = Field(default_factory=lambda: ["READ"], max_length=2)


def _safe_wallet_value(value: Any) -> str | None:
    if value is None:
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not number.is_finite():
        return None
    return format(number, "f")


def _wallet_snapshot(payload: dict[str, Any], wallet_type: str) -> list[dict[str, Any]]:
    wallets = payload.get("wallets")
    if not isinstance(wallets, list):
        raise TradingBotCredentialError("wallet_response_unavailable")
    result = []
    for wallet in wallets:
        if not isinstance(wallet, dict):
            continue
        currency = str(wallet.get("currency") or "").strip().lower()
        if not currency or len(currency) > 16:
            continue
        result.append({
            "currency": currency,
            "type": wallet_type,
            "active_balance": _safe_wallet_value(wallet.get("activeBalance")),
            "blocked_balance": _safe_wallet_value(wallet.get("blockedBalance")),
            "total_balance": _safe_wallet_value(wallet.get("balance")),
        })
    return result


def _raise_credential_error(exc: Exception) -> None:
    code = str(exc)
    if code in {
        "nobitex_not_connected",
        "invalid_permissions",
        "read_permission_required",
        "unsupported_permission_requested",
        "invalid_public_key",
        "private_key_required",
        "nobitex_private_key_missing",
        "nobitex_private_key_invalid",
        "nobitex_ed25519_private_key_must_be_32_bytes",
    }:
        raise HTTPException(status_code=400, detail=code) from None
    if code == "trading_bot_encryption_key_not_configured":
        raise HTTPException(
            status_code=503, detail="credential_encryption_not_configured"
        ) from None
    if isinstance(exc, CredentialEncryptionError):
        raise HTTPException(status_code=503, detail="credential_encryption_unavailable") from None
    if isinstance(exc, NobitexApiKeyError):
        raise HTTPException(status_code=502, detail=code) from None
    if isinstance(exc, TradingBotCredentialError):
        raise HTTPException(status_code=502, detail=code) from None
    raise HTTPException(status_code=502, detail="nobitex_connection_failed") from None


@router.get("/connection")
def get_connection_status(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    row = get_nobitex_credential(session, user_id=user.id)
    return {"ok": True, "connection": credential_status(row)}


@router.put("/connection")
def connect_nobitex(
    body: NobitexConnectionRequest,
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    rate_limit_for(request, "trading_bot_credential_write_ip", limit=10, window_sec=3600)
    rate_limit(f"trading_bot_credential_write_user:{user.id}", limit=4, window_sec=3600)
    try:
        connection = register_nobitex_credential(
            session,
            user_id=user.id,
            public_key=body.public_key,
            private_key=body.private_key.get_secret_value(),
            permissions=body.permissions,
        )
    except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
        _raise_credential_error(exc)
    except Exception:
        # Do not log request bodies or exception text: the request contains a private key.
        logger.error("[TradingBot] Nobitex credential registration failed (user_id=%s)", user.id)
        raise HTTPException(status_code=500, detail="credential_registration_failed") from None
    return {"ok": True, "connection": connection}


@router.get("/account/wallets")
def get_wallet_snapshot(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    try:
        client = build_nobitex_client_for_user(session, user_id=user.id)
        spot_payload = client.list_wallets("spot")
        margin_payload = client.list_wallets("margin")
        wallets = _wallet_snapshot(spot_payload, "spot") + _wallet_snapshot(margin_payload, "margin")
        mark_nobitex_verified(session, user_id=user.id)
    except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
        _raise_credential_error(exc)
    except Exception:
        logger.error("[TradingBot] Nobitex wallet snapshot failed (user_id=%s)", user.id)
        raise HTTPException(status_code=502, detail="wallet_snapshot_unavailable") from None
    return {
        "ok": True,
        "provider": "nobitex",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "wallets": wallets,
    }


@router.delete("/connection")
def disconnect_nobitex(
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    rate_limit_for(request, "trading_bot_credential_revoke_ip", limit=10, window_sec=3600)
    try:
        connection = revoke_nobitex_credential(session, user_id=user.id)
    except Exception:
        logger.error("[TradingBot] Nobitex credential revocation failed (user_id=%s)", user.id)
        raise HTTPException(status_code=500, detail="credential_revocation_failed") from None
    return {"ok": True, "connection": connection}
