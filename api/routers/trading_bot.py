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
from services.nobitex_margin_market_catalog import (
    NobitexMarketDataError,
    evaluate_user_delegation,
    fetch_public_margin_market_catalog,
)
from services.nobitex_wallet_valuation import value_wallet_snapshot
from services.trading_bot_equity_snapshots import record_wallet_equity_snapshot
from services.trading_bot_credentials import (
    TradingBotCredentialError,
    credential_status,
    get_nobitex_credential,
    mark_nobitex_verified,
    register_nobitex_credential,
    revoke_nobitex_credential,
)
from services.trading_bot_provider_registry import build_exchange_client_for_user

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
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    # Two private wallet-list requests per refresh; stay below Nobitex's
    # documented per-account wallet-list rate limit.
    rate_limit_for(request, "trading_bot_wallets_ip", limit=12, window_sec=120)
    rate_limit(f"trading_bot_wallets_user:{user.id}", limit=8, window_sec=120)
    try:
        client = build_exchange_client_for_user(session, user_id=user.id, provider="nobitex")
        spot_payload = client.list_wallets("spot")
        margin_payload = client.list_wallets("margin")
        raw_wallets = _wallet_snapshot(spot_payload, "spot") + _wallet_snapshot(margin_payload, "margin")
        wallets, wallet_totals_toman = value_wallet_snapshot(raw_wallets)
        mark_nobitex_verified(session, user_id=user.id)
    except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
        _raise_credential_error(exc)
    except Exception:
        logger.error("[TradingBot] Nobitex wallet snapshot failed (user_id=%s)", user.id)
        raise HTTPException(status_code=502, detail="wallet_snapshot_unavailable") from None
    account_value_change = record_wallet_equity_snapshot(
        session,
        user_id=user.id,
        totals=wallet_totals_toman,
    )
    return {
        "ok": True,
        "provider": "nobitex",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "wallets": wallets,
        "wallet_totals_toman": wallet_totals_toman,
        "account_value_change_today": account_value_change,
        "minimum_visible_value_toman": "1000",
    }


@router.get("/account/positions")
def get_active_margin_positions(
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Return the authenticated user's active margin positions (read-only)."""
    rate_limit_for(request, "trading_bot_positions_ip", limit=12, window_sec=3600)
    rate_limit(f"trading_bot_positions_user:{user.id}", limit=6, window_sec=60)
    try:
        client = build_exchange_client_for_user(session, user_id=user.id, provider="nobitex")
        payload = client.list_positions()
        positions = payload.get("positions")
        if not isinstance(positions, list):
            raise TradingBotCredentialError("position_response_unavailable")
        safe_fields = (
            "id", "srcCurrency", "dstCurrency", "side", "status", "marginType",
            "collateral", "leverage", "openedAt", "liquidationPrice", "entryPrice",
            "delegatedAmount", "liability", "totalAsset", "marginRatio",
            "unrealizedPNL", "unrealizedPNLPercent", "expirationDate",
            "extensionFee", "markPrice",
        )
        normalized = []
        for item in positions:
            if not isinstance(item, dict):
                continue
            row = {key: item.get(key) for key in safe_fields if key in item}
            row["id"] = str(row.get("id") or "")
            row["srcCurrency"] = str(row.get("srcCurrency") or "").upper()
            row["dstCurrency"] = str(row.get("dstCurrency") or "").upper()
            row["side"] = str(row.get("side") or "").lower()
            row["status"] = str(row.get("status") or "")
            for key in (
                "collateral", "leverage", "liquidationPrice", "entryPrice",
                "delegatedAmount", "liability", "totalAsset", "marginRatio",
                "unrealizedPNL", "unrealizedPNLPercent", "extensionFee", "markPrice",
            ):
                if key in row:
                    row[key] = _safe_wallet_value(row[key])
            normalized.append(row)
        mark_nobitex_verified(session, user_id=user.id)
    except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
        _raise_credential_error(exc)
    except Exception:
        logger.error("[TradingBot] Active position read failed (user_id=%s)", user.id)
        raise HTTPException(status_code=502, detail="position_snapshot_unavailable") from None
    return {
        "ok": True,
        "provider": "nobitex",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "positions": normalized,
        "has_next": bool(payload.get("hasNext", False)),
        "execution_authorized": False,
    }


@router.get("/account/margin-markets")
def get_margin_market_capabilities(
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Read-only shortlist of margin markets and this account's delegation limits."""
    rate_limit_for(request, "trading_bot_margin_markets_ip", limit=6, window_sec=3600)
    rate_limit(f"trading_bot_margin_markets_user:{user.id}", limit=1, window_sec=60)

    candidate_symbols = (
        "BTCUSDT",
        "ETHUSDT",
        "SOLUSDT",
        "XRPUSDT",
        "XAUTUSDT",
        "PAXGUSDT",
    )
    try:
        client = build_exchange_client_for_user(session, user_id=user.id, provider="nobitex")
        catalog = fetch_public_margin_market_catalog()
        market_rows = catalog.get("markets")
        if not isinstance(market_rows, list):
            raise NobitexMarketDataError("nobitex_market_metadata_unavailable")
        by_symbol = {
            str(row.get("symbol") or "").upper(): row
            for row in market_rows
            if isinstance(row, dict) and row.get("symbol")
        }
        result = []
        for symbol in candidate_symbols:
            public_market = by_symbol.get(symbol)
            if public_market is None:
                result.append({
                    "symbol": symbol,
                    "market_supported": False,
                    "market_active": False,
                    "buy_enabled": False,
                    "sell_enabled": False,
                    "pool_status": "not_listed",
                    "public_market_gate_passed": False,
                    "user_delegation_verified": False,
                    "user_tradeable": False,
                    "user_tradeable_sides": [],
                    "user_max_leverage_by_side": {"buy": None, "sell": None},
                    "delegation_status": "market_not_listed",
                    "execution_authorized": False,
                })
                continue

            # Read account delegation independently from public pool metadata.
            # Pool matching can be incomplete; do not misreport account limits as absent.
            try:
                delegation = client.get_delegation_limit(symbol)
                evaluated = evaluate_user_delegation(public_market, delegation)
            except (NobitexApiKeyError, TradingBotCredentialError, CredentialEncryptionError) as exc:
                evaluated = evaluate_user_delegation(public_market, None)
                evaluated["delegation_status"] = "read_failed"
                evaluated["delegation_error"] = str(exc)[:80]
            evaluated["execution_authorized"] = False
            result.append(evaluated)

        mark_nobitex_verified(session, user_id=user.id)
    except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
        _raise_credential_error(exc)
    except NobitexMarketDataError:
        raise HTTPException(status_code=502, detail="margin_market_catalog_unavailable") from None
    except Exception:
        logger.error("[TradingBot] Margin market capability read failed (user_id=%s)", user.id)
        raise HTTPException(status_code=502, detail="margin_market_capabilities_unavailable") from None

    return {
        "ok": True,
        "provider": "nobitex",
        "quote_currency": catalog.get("quote_currency", "USDT"),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "markets": result,
        "execution_authorized": False,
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
