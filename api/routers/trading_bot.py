"""Authenticated user endpoints for secure Nobitex connection management."""
from __future__ import annotations

import logging
import json
import hashlib
from io import BytesIO

import requests
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation, ROUND_DOWN
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, or_
from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.styles import Alignment, Font, PatternFill
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlmodel import Session, select

from api.config import BASE_DIR, settings
from api.database import engine, get_session
from api.deps import get_current_user_detached, rate_limit, rate_limit_for, rate_limit_user, require_admin
from api.models import User, TradingBotMainSettings, TradingBotMainOrder, TradingBotMainOrderEvent
from services.nobitex_api_key_client import NobitexApiKeyError
from services.trading_bot_credential_crypto import CredentialEncryptionError
from services.nobitex_margin_market_catalog import (
    NobitexMarketDataError,
    evaluate_user_delegation,
    fetch_public_margin_market_catalog,
    validate_margin_leverage,
)
from services.nobitex_market_rules import (
    MARGIN_POSITION_CLOSE_AMOUNT_STEP,
    USER_OBSERVED_MARGIN_MIN_NOTIONAL_USDT,
    NobitexMarketRulesError,
    fetch_public_market_rules,
    round_price_to_step,
    round_quantity_down,
)
from services.nobitex_wallet_valuation import value_wallet_snapshot
from services.trading_bot_equity_snapshots import record_wallet_equity_snapshot
from services.trading_bot_main_reconciliation import (
    MainOrderReconciliationError,
    reconcile_margin_entry_position,
)
from services.trading_bot_main_order_ledger import (
    MainOrderLedgerError,
    confirm_main_order_review as record_main_order_confirmation,
    create_review_draft_main_order,
    get_user_main_order,
    has_unresolved_user_main_orders,
    list_user_main_orders,
    persist_main_order_oco_plan,
    record_main_order_oco_pair_result,
    record_main_order_reconciliation,
    reconcile_main_order_oco_pair_snapshot,
    mark_main_order_oco_failure,
)
from services.trading_bot_main_oco import (
    MainOcoPlanningError,
    verify_main_oco_position_snapshot,
    verify_main_oco_aggregate_snapshot,
)
from services.trading_bot_main_settings import (
    MainTradingSettingsError,
    normalize_main_trading_settings,
)
from services.trading_bot_credentials import (
    TradingBotCredentialError,
    credential_status,
    get_nobitex_credential,
    mark_nobitex_verified,
    register_nobitex_credential,
    revoke_nobitex_credential,
)
from services.trading_bot_provider_registry import build_exchange_client_for_user
from services.trading_bot_paper_daily_risk import (
    PaperDailyRiskError,
    read_daily_paper_baseline,
)
from services.trading_bot_paper_costs import (
    PaperExecutionCostError,
    validate_paper_execution_costs,
)
from services.trading_bot_paper_entry import (
    PaperEntryError,
    create_confirmed_paper_entry,
)
from services.trading_bot_paper_close import (
    PaperCloseError,
    close_paper_position_manually,
    preview_paper_position_close,
)
from services.trading_bot_paper_entry_guard import PaperEntryGuardError
from services.trading_bot_paper_engine import PaperTradeError
from services.trading_bot_paper_orderbook import PaperOrderBookError
from services.subscription_service import get_current_bot_subscription, sync_subscription_status
from services.trading_bot_opportunity_preferences import (
    MAX_CUSTOM_SYMBOLS,
    MAX_SELECTED_SYMBOLS,
    DEFAULT_SYMBOLS,
    DEFAULT_TIMEFRAMES,
    OpportunityPreferencesError,
    available_nobitex_margin_symbols,
    default_opportunity_preferences,
    filter_candidate_directions,
    validate_opportunity_preferences,
)

logger = logging.getLogger(__name__)


def require_bot_subscription(
    user: User = Depends(get_current_user_detached),
) -> User:
    """Check the bot add-on in a short-lived session before endpoint work begins."""
    if user.is_admin:
        return user
    with Session(engine) as session:
        if sync_subscription_status(session, user.id):
            session.commit()
        if get_current_bot_subscription(session, user.id) is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="trading_bot_addon_required",
            )
    return user


router = APIRouter(
    prefix="/trading-bot",
    tags=["Trading Bot"],
    dependencies=[Depends(require_bot_subscription)],
)


def _paper_auto_entry_worker_configured() -> bool:
    """Mirror the Scheduler's .env-backed deployment flag, not runtime health."""
    return bool(settings.TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED)


def _paper_worker_runtime_status(now: datetime) -> dict:
    """Read only the shared Scheduler heartbeat and bounded paper-worker timestamps."""
    status_path = BASE_DIR / "data" / "scheduler_status.json"
    try:
        payload = json.loads(status_path.read_text(encoding="utf-8"))
        heartbeat = datetime.fromisoformat(payload["heartbeat_at"])
        if heartbeat.tzinfo is None:
            heartbeat = heartbeat.replace(tzinfo=timezone.utc)
        heartbeat_age = max(
            0, int((now - heartbeat.astimezone(timezone.utc)).total_seconds())
        )
        scheduler = {
            "status": "healthy" if heartbeat_age <= 180 else "stale",
            "heartbeat_at": heartbeat.isoformat(),
            "age_seconds": heartbeat_age,
        }
        scheduled_ids = {
            str(item.get("id"))
            for item in payload.get("jobs", [])
            if isinstance(item, dict) and item.get("id")
        }
        recorded_workers = payload.get("worker_jobs")
        if not isinstance(recorded_workers, dict):
            recorded_workers = {}
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        scheduler = {"status": "unknown", "heartbeat_at": None, "age_seconds": None}
        scheduled_ids = set()
        recorded_workers = {}

    workers = {}
    for job_id, stale_after in (
        ("trading_bot_paper_position_manager", 180),
        ("trading_bot_paper_quote_exit_manager", 15),
        ("trading_bot_paper_auto_entry", 900),
    ):
        recorded = recorded_workers.get(job_id)
        if not isinstance(recorded, dict):
            recorded = {}
        enabled = job_id in scheduled_ids and recorded.get("enabled") is not False
        completed_at = recorded.get("last_completed_at")
        age_seconds = None
        if isinstance(completed_at, str):
            try:
                completed = datetime.fromisoformat(completed_at)
                if completed.tzinfo is None:
                    completed = completed.replace(tzinfo=timezone.utc)
                age_seconds = max(
                    0, int((now - completed.astimezone(timezone.utc)).total_seconds())
                )
            except ValueError:
                age_seconds = None
        if scheduler["status"] == "unknown":
            worker_status = "unknown"
        elif not enabled:
            worker_status = "disabled"
        elif age_seconds is None:
            worker_status = "waiting"
        elif recorded.get("last_status") == "error":
            worker_status = "error"
        elif age_seconds > stale_after:
            worker_status = "stale"
        else:
            worker_status = "healthy"
        quote_at = recorded.get("last_quote_observed_at")
        workers[job_id] = {
            "status": worker_status,
            "last_completed_at": completed_at if isinstance(completed_at, str) else None,
            "last_quote_observed_at": (
                quote_at if job_id == "trading_bot_paper_quote_exit_manager"
                and isinstance(quote_at, str) else None
            ),
            "age_seconds": age_seconds,
        }

    # "Open-position management" is healthy only when both candle-based
    # management and the fast executable-book exit loop are healthy.
    position_status = workers["trading_bot_paper_position_manager"]["status"]
    quote_status = workers["trading_bot_paper_quote_exit_manager"]["status"]
    if "error" in {position_status, quote_status}:
        management_status = "error"
    elif "unknown" in {position_status, quote_status}:
        management_status = "unknown"
    elif "disabled" in {position_status, quote_status}:
        management_status = "disabled"
    elif "stale" in {position_status, quote_status}:
        management_status = "stale"
    elif "waiting" in {position_status, quote_status}:
        management_status = "waiting"
    else:
        management_status = "healthy"
    workers["trading_bot_paper_position_management"] = {
        "status": management_status,
        "last_completed_at": min(
            (
                item["last_completed_at"]
                for item in (
                    workers["trading_bot_paper_position_manager"],
                    workers["trading_bot_paper_quote_exit_manager"],
                )
                if item["last_completed_at"]
            ),
            default=None,
        ),
        "age_seconds": max(
            (
                item["age_seconds"]
                for item in (
                    workers["trading_bot_paper_position_manager"],
                    workers["trading_bot_paper_quote_exit_manager"],
                )
                if item["age_seconds"] is not None
            ),
            default=None,
        ),
    }
    return {"scheduler": scheduler, "workers": workers}


class MainTradingSettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allocation_usdt: str = Field(default="1000", min_length=1, max_length=48)
    allocation_mode: Literal["fixed", "wallet_pct"] = "fixed"
    wallet_percentage: str | None = Field(default=None, min_length=1, max_length=24)
    max_margin_per_trade_usdt: str = Field(default="100", min_length=1, max_length=48)
    max_margin_per_trade_mode: Literal["fixed", "percentage"] = "fixed"
    max_margin_per_trade_pct: str | None = Field(default=None, min_length=1, max_length=24)
    risk_per_trade_pct: str = Field(default="1", min_length=1, max_length=24)
    max_daily_loss_pct: str = Field(default="3", min_length=1, max_length=24)
    max_concurrent_positions: int = Field(default=2, strict=True, ge=1, le=5)
    max_daily_trades: int = Field(default=10, strict=True, ge=1, le=10)
    max_leverage: Decimal = Field(default=Decimal("3"), ge=Decimal("1"), le=Decimal("10"), multiple_of=Decimal("0.5"))
    risk_profile: Literal["conservative", "aggressive", "high_leverage"] | None = None
    risk_acknowledged: bool = Field(default=False, strict=True)
    fee_rate: str = Field(default="0.0013", min_length=1, max_length=24)
    slippage_rate: str = Field(default="0.0005", min_length=1, max_length=24)
    symbols: list[str] = Field(min_length=1, max_length=10)
    timeframes: list[str] = Field(min_length=1, max_length=3)
    direction: Literal["long", "short", "both"] = "both"
    analysis_risk_profile: Literal["conservative", "aggressive"] = "aggressive"
    move_stop_to_breakeven_after_tp1: bool = Field(default=True, strict=True)
    manual_approval_required: Literal[True] = True  # هر سفارش فقط با تأیید خود کاربر؛ نه مدیر


class MainAccountPreflightRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    market_symbol: str = Field(min_length=5, max_length=24, pattern=r"^[A-Z0-9]+$")
    direction: Literal["long", "short"]
    leverage: Decimal = Field(ge=Decimal("1"), le=Decimal("10"), multiple_of=Decimal("0.5"))


class MainRiskPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    market_symbol: str = Field(min_length=5, max_length=24, pattern=r"^[A-Z0-9]+$")
    timeframe: str = Field(min_length=1, max_length=32)
    direction: Literal["long", "short"]
    leverage: Decimal = Field(ge=Decimal("1"), le=Decimal("10"), multiple_of=Decimal("0.5"))


class MainOrderConfirmationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirmation_token: SecretStr = Field(min_length=32, max_length=256)


class NobitexConnectionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    public_key: str = Field(min_length=4, max_length=512)
    private_key: SecretStr
    permissions: list[str] = Field(default_factory=lambda: ["READ"], max_length=8)


def _safe_wallet_value(value: Any) -> str | None:
    if value is None:
        return None
    try:
        normalized = str(value).strip().replace("−", "-").replace("–", "-").replace("—", "-")
        number = Decimal(normalized)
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


def _margin_market_catalog_for_user(
    session: Session, user_id: int, *, force_refresh: bool = False
) -> dict[str, Any]:
    """Use personalized market leverage when a READ key exists; otherwise public metadata.

    Paper mode remains independent of wallet balances and delegation capacity.
    The authenticated market list only supplies the account-tier market leverage
    cap; it does not authorize or submit an order.
    """
    row = get_nobitex_credential(session, user_id=user_id)
    if row is not None and row.status == "active":
        try:
            client = build_exchange_client_for_user(session, user_id=user_id)
            session.close()
            return fetch_public_margin_market_catalog(
                api_client=client,
                cache_key=f"user-market-catalog:{user_id}",
                force_refresh=force_refresh,
            )
        except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError):
            raise
        except NobitexMarketDataError:
            raise
        except Exception as exc:
            raise NobitexMarketDataError("nobitex_market_metadata_unavailable") from exc

    session.close()
    try:
        with requests.Session() as public_session:
            return fetch_public_margin_market_catalog(
                session=public_session,
                cache_key="public",
                force_refresh=force_refresh,
            )
    except NobitexMarketDataError:
        raise
    except Exception as exc:
        raise NobitexMarketDataError("nobitex_market_metadata_unavailable") from exc

def _main_margin_market_catalog_for_user(
    session: Session, user_id: int, *, force_refresh: bool = False
) -> dict[str, Any]:
    """Read personalized Nobitex market leverage using this account's READ API key."""
    try:
        client = build_exchange_client_for_user(session, user_id=user_id)
        session.close()
        return fetch_public_margin_market_catalog(
            api_client=client,
            cache_key=f"main-account:{user_id}",
            force_refresh=force_refresh,
        )
    except NobitexMarketDataError:
        raise
    except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError):
        raise
    except Exception as exc:
        raise NobitexMarketDataError("nobitex_market_metadata_unavailable") from exc


def _fresh_main_margin_market_catalog(session: Session, user_id: int) -> dict[str, Any]:
    """Force a personalized market/leverage refresh before account risk checks."""
    return _main_margin_market_catalog_for_user(session, user_id, force_refresh=True)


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
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    row = get_nobitex_credential(session, user_id=user.id)
    return {"ok": True, "connection": credential_status(row)}


@router.get("/market-calendar")
def get_trading_bot_market_calendar(_user: User = Depends(get_current_user_detached)):
    """Return reference-market closures for gold-backed symbols and 24/7 crypto."""
    from services.trading_bot_market_calendar import (
        get_market_calendar_status as build_market_calendar_status,
    )

    return {
        "ok": True,
        **build_market_calendar_status(["XAUTUSDT", "BTCUSDT"]),
    }


@router.get("/main/settings")
def get_main_trading_settings(
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Return user-isolated main settings; never reads or mutates demo config."""
    row = session.exec(
        _select(TradingBotMainSettings).where(
            TradingBotMainSettings.user_id == user.id
        )
    ).first()
    from services.trading_bot_main_orchestrator import load_main_manual_gate_policy_from_env
    _policy = load_main_manual_gate_policy_from_env()
    if row is not None:
        try:
            payload = json.loads(row.settings_json or "{}")
        except (TypeError, ValueError, json.JSONDecodeError):
            raise HTTPException(status_code=500, detail="main_settings_storage_invalid") from None
        settings_out = dict(payload) if isinstance(payload, dict) else payload
        if isinstance(settings_out, dict):
            settings_out["execution_authorized"] = _policy.execution_authorized
            settings_out["live_orders_enabled"] = _policy.live_orders_enabled
        return {
            "ok": True,
            "configured": True,
            "settings": settings_out,
            "updated_at": row.updated_at.isoformat() if row.updated_at else None,
            "execution_authorized": _policy.execution_authorized,
            "live_orders_enabled": _policy.live_orders_enabled,
        }
    return {
        "ok": True,
        "configured": False,
        "settings": {
            "mode": "semi_auto",
            "allocation_usdt": "1000",
            "max_margin_per_trade_usdt": "100",
            "max_margin_per_trade_mode": "percentage",
            "max_margin_per_trade_pct": "10",
            "risk_per_trade_pct": "1",
            "max_daily_loss_pct": "3",
            "max_concurrent_positions": 2,
            "max_daily_trades": 10,
            "max_leverage": 3,
            "risk_profile": "conservative",
            "risk_acknowledged": False,
            "fee_rate": "0.0013",
            "slippage_rate": "0.0005",
            "allocation_mode": "fixed",
            "wallet_percentage": None,
            "wallet_active_balance_usdt": None,
            "wallet_snapshot_at": None,
            "symbols": list(DEFAULT_SYMBOLS),
            "timeframes": list(DEFAULT_TIMEFRAMES),
            "direction": "both",
            "analysis_risk_profile": "aggressive",
            "move_stop_to_breakeven_after_tp1": True,
            "manual_approval_required": True,
            "live_orders_enabled": _policy.live_orders_enabled,
            "withdrawals_enabled": False,
            "execution_authorized": _policy.execution_authorized,
        },
        "updated_at": None,
        "execution_authorized": _policy.execution_authorized,
        "live_orders_enabled": _policy.live_orders_enabled,
    }


@router.put("/main/settings")
def save_main_trading_settings(
    body: MainTradingSettingsRequest,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Persist isolated main-account policy; this endpoint never enables orders."""
    rate_limit_user(request, "trading_bot_main_settings_user", user.id, limit=20, window_sec=60)
    owner = session.exec(_select(User).where(User.id == user.id).with_for_update()).first()
    if owner is None:
        raise HTTPException(status_code=404, detail="user_not_found")
    from core.contracts import TIMEFRAME_SPECS

    settings_payload = body.model_dump()
    wallet_active_balance_usdt = None
    wallet_snapshot_at = None
    if body.allocation_mode == "wallet_pct":
        try:
            percentage = Decimal(str(body.wallet_percentage))
        except (InvalidOperation, TypeError, ValueError):
            raise HTTPException(status_code=422, detail="invalid_wallet_percentage") from None
        if not percentage.is_finite() or not Decimal("0.1") <= percentage <= Decimal("100"):
            raise HTTPException(status_code=422, detail="wallet_percentage_out_of_range")
        try:
            exchange_client = build_exchange_client_for_user(session, user_id=user.id)
            session.close()
            margin_payload = exchange_client.list_wallets("margin")
            margin_wallets = _wallet_snapshot(margin_payload, "margin")
            _, wallet_valuation = value_wallet_snapshot(margin_wallets)
        except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
            _raise_credential_error(exc)
        except Exception:
            logger.warning("[TradingBot] Main capital wallet snapshot failed (user_id=%s)", user.id)
            raise HTTPException(status_code=502, detail="wallet_snapshot_unavailable") from None
        wallet_active_balance_usdt = wallet_valuation.get("margin_active_usdt")
        if wallet_valuation.get("margin_usdt_valuation_complete") != "true" or wallet_active_balance_usdt is None:
            raise HTTPException(status_code=422, detail="wallet_active_balance_unavailable")
        calculated_allocation = (Decimal(wallet_active_balance_usdt) * percentage / Decimal("100")).quantize(Decimal("0.0001"), rounding=ROUND_DOWN)
        if calculated_allocation <= 0:
            raise HTTPException(status_code=422, detail="wallet_available_equity_below_precision")
        settings_payload["allocation_usdt"] = format(calculated_allocation, "f")
        settings_payload["wallet_percentage"] = format(percentage, "f")
        wallet_snapshot_at = datetime.now(timezone.utc).isoformat()
    try:
        normalized = normalize_main_trading_settings(
            settings_payload,
            is_admin=bool(user.is_admin),
            valid_timeframes=set(TIMEFRAME_SPECS),
        )
    except MainTradingSettingsError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    normalized["allocation_mode"] = body.allocation_mode
    normalized["wallet_percentage"] = settings_payload.get("wallet_percentage") if body.allocation_mode == "wallet_pct" else None
    normalized["wallet_active_balance_usdt"] = wallet_active_balance_usdt
    normalized["wallet_snapshot_at"] = wallet_snapshot_at

    # Settings may only reference currently supported, active Nobitex USDT
    # margin markets. Re-check the side capability server-side; frontend
    # filtering is presentation, not a security or correctness boundary.
    try:
        catalog = _margin_market_catalog_for_user(session, user.id)
        available_markets = available_nobitex_margin_symbols(catalog)
        market_by_symbol = {row["symbol"]: row for row in available_markets}
    except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
        _raise_credential_error(exc)
    except (NobitexMarketDataError, OpportunityPreferencesError, ValueError, TypeError):
        raise HTTPException(status_code=503, detail="main_market_universe_unavailable") from None

    for symbol in normalized["symbols"]:
        market = market_by_symbol.get(symbol)
        if market is None:
            raise HTTPException(status_code=422, detail="main_symbol_not_available")
        if normalized["direction"] == "long" and market.get("buy_enabled") is not True:
            raise HTTPException(status_code=422, detail="main_symbol_buy_unavailable")
        if normalized["direction"] == "short" and market.get("sell_enabled") is not True:
            raise HTTPException(status_code=422, detail="main_symbol_sell_unavailable")
        if normalized["direction"] == "both" and not (
            market.get("buy_enabled") is True or market.get("sell_enabled") is True
        ):
            raise HTTPException(status_code=422, detail="main_symbol_direction_unavailable")

    row = session.exec(
        _select(TradingBotMainSettings).where(
            TradingBotMainSettings.user_id == user.id
        ).with_for_update()
    ).first()
    now = datetime.now(timezone.utc)
    if row is None:
        row = TradingBotMainSettings(
            user_id=user.id,
            settings_json=json.dumps(normalized, separators=(",", ":"), sort_keys=True),
            updated_at=now,
        )
    else:
        row.settings_json = json.dumps(normalized, separators=(",", ":"), sort_keys=True)
        row.updated_at = now
    session.add(row)
    session.commit()
    session.refresh(row)
    return {
        "ok": True,
        "configured": True,
        "settings": normalized,
        "updated_at": row.updated_at.isoformat() if row.updated_at else now.isoformat(),
        "execution_authorized": False,
    }


@router.get("/main/opportunities")
def get_main_opportunities(
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Run Trademun's swing analyzer for main-account settings, without paper sessions or orders."""
    rate_limit_for(request, "trading_bot_main_opportunities_ip", limit=60, window_sec=3600)
    rate_limit_user(request, "trading_bot_main_opportunities_user", user.id, limit=12, window_sec=60)

    from core.contracts import TIMEFRAME_SPECS
    from services.trading_bot_opportunity_selector import rank_opportunity_candidates
    from services.trading_bot_signal_benchmark import load_opportunity_signal_report
    from services.trading_bot_signal_provider import analyze_bot_symbol

    try:
        available_markets = available_nobitex_margin_symbols(
            _main_margin_market_catalog_for_user(session, user.id)
        )
    except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
        _raise_credential_error(exc)
    except (NobitexMarketDataError, OpportunityPreferencesError, ValueError, TypeError):
        raise HTTPException(status_code=503, detail="main_market_universe_unavailable") from None

    settings_row = session.exec(
        _select(TradingBotMainSettings).where(
            TradingBotMainSettings.user_id == user.id
        )
    ).first()
    if settings_row is not None:
        try:
            stored = json.loads(settings_row.settings_json or "{}")
            if not isinstance(stored, dict):
                raise ValueError("invalid_main_settings_storage")
            main_config = normalize_main_trading_settings(
                stored,
                is_admin=bool(user.is_admin),
                valid_timeframes=set(TIMEFRAME_SPECS),
            )
        except (TypeError, ValueError, json.JSONDecodeError, MainTradingSettingsError):
            raise HTTPException(status_code=409, detail="main_settings_require_review") from None
    else:
        available_symbols = {row["symbol"] for row in available_markets}
        selected_defaults = [symbol for symbol in DEFAULT_SYMBOLS if symbol in available_symbols]
        if not selected_defaults and available_markets:
            selected_defaults = [available_markets[0]["symbol"]]
        if not selected_defaults:
            raise HTTPException(status_code=503, detail="no_supported_margin_markets_available")
        main_config = normalize_main_trading_settings(
            {
                "allocation_usdt": "1000",
                "max_margin_per_trade_usdt": "100",
                "max_margin_per_trade_mode": "percentage",
                "max_margin_per_trade_pct": "10",
                "risk_per_trade_pct": "1",
                "max_daily_loss_pct": "3",
                "max_concurrent_positions": 2,
                "max_daily_trades": 10,
                "max_leverage": 3,
                "fee_rate": "0.0013",
                "slippage_rate": "0.0005",
                "symbols": selected_defaults,
                "timeframes": list(DEFAULT_TIMEFRAMES),
                "direction": "both",
                "analysis_risk_profile": "aggressive",
                "move_stop_to_breakeven_after_tp1": True,
                "manual_approval_required": True,
            },
            is_admin=bool(user.is_admin),
            valid_timeframes=set(TIMEFRAME_SPECS),
        )

    market_by_symbol = {row["symbol"]: row for row in available_markets}
    unavailable = [symbol for symbol in main_config["symbols"] if symbol not in market_by_symbol]
    if unavailable:
        raise HTTPException(status_code=409, detail="main_market_selection_requires_update")

    ticker_to_symbol = {
        row["ticker"]: row["symbol"]
        for row in available_markets
        if row["symbol"] in main_config["symbols"]
    }
    if not ticker_to_symbol:
        raise HTTPException(status_code=409, detail="main_market_selection_empty")

    # The market catalog and settings are now in memory; release the DB
    # connection before running potentially slow multi-symbol analysis.
    session.close()
    candidates: list[dict[str, Any]] = []
    analysis_errors: list[dict[str, str]] = []
    analysis_diagnostics: list[dict[str, Any]] = []
    for ticker, market_symbol in ticker_to_symbol.items():
        try:
            result = analyze_bot_symbol(
                ticker,
                timeframes=tuple(main_config["timeframes"]),
                risk_profile=main_config["analysis_risk_profile"],
                strategy="swing",
            )
            rows = result.get("candidates", [])
            if isinstance(rows, list):
                for candidate in rows:
                    if (
                        isinstance(candidate, dict)
                        and candidate.get("ticker") == ticker
                        and candidate.get("source") == "nobitex"
                        and candidate.get("market_type") == "futures"
                        and candidate.get("timeframe") in main_config["timeframes"]
                        and candidate.get("risk_profile") == main_config["analysis_risk_profile"]
                        and candidate.get("strategy") == "swing"
                        and candidate.get("direction") in {"long", "short"}
                        and candidate.get("execution_authorized") is False
                    ):
                        candidates.append({**candidate, "market_symbol": market_symbol})
            rejected_rows = result.get("rejected", [])
            if isinstance(rejected_rows, list):
                for rejected in rejected_rows:
                    if (
                        isinstance(rejected, dict)
                        and rejected.get("timeframe") in main_config["timeframes"]
                        and isinstance(rejected.get("reason"), str)
                    ):
                        analysis_diagnostics.append({
                            "symbol": market_symbol,
                            "timeframe": rejected["timeframe"],
                            "reason": rejected["reason"][:80],
                        })
        except Exception as exc:
            logger.warning(
                "[TradingBot] Main opportunity analysis failed (symbol=%s, error=%s)",
                market_symbol, type(exc).__name__,
            )
            analysis_errors.append({"symbol": market_symbol, "reason": "analysis_unavailable"})

    try:
        signal_report, benchmark_source = load_opportunity_signal_report(
            session,
            remote_url=settings.TRADING_BOT_BENCHMARK_URL,
            api_key=settings.TRADING_BOT_BENCHMARK_API_KEY or settings.ADMIN_API_KEY,
        )
    except Exception as exc:
        logger.warning("[TradingBot] Main opportunity benchmark unavailable (error=%s)", type(exc).__name__)
        signal_report, benchmark_source = {"meta": {}, "by": {}, "overall": {}}, "unavailable"

    filtered_candidates = filter_candidate_directions(candidates, main_config["direction"])
    ranked_result = rank_opportunity_candidates(
        filtered_candidates,
        signal_report if isinstance(signal_report, dict) else {},
        min_group_samples=20,
    )

    # Public exchange side flags are a hard screen. Personal delegation, pool
    # capacity, fresh positions, wallet equity and order-book depth are checked
    # separately immediately before any future manual order review.
    ranked_candidates = []
    blocked_candidates = list(ranked_result["blocked_candidates"])
    for candidate in ranked_result["ranked_candidates"]:
        symbol = str(candidate.get("market_symbol") or "").upper()
        direction = str(candidate.get("direction") or "").lower()
        market = market_by_symbol.get(symbol, {})
        side_enabled = (
            market.get("buy_enabled") is True if direction == "long"
            else market.get("sell_enabled") is True if direction == "short"
            else False
        )
        annotated = {
            **candidate,
            "market_side_enabled": side_enabled,
            "market_max_leverage": market.get("max_leverage"),
            "account_preflight_required": True,
            "execution_authorized": False,
        }
        if side_enabled:
            ranked_candidates.append(annotated)
        else:
            annotated["screening_passed"] = False
            annotated["screening_reasons"] = list(annotated.get("screening_reasons") or []) + ["market_side_disabled"]
            blocked_candidates.append(annotated)

    return {
        "ok": True,
        "provider": "nobitex",
        "market_type": "futures",
        "quote_currency": "USDT",
        "scan_at": datetime.now(timezone.utc).isoformat(),
        "analysis_configuration": {
            "symbols": list(main_config["symbols"]),
            "analyzer_timeframes": list(main_config["timeframes"]),
            "direction_filter": main_config["direction"],
            "risk_profile": main_config["analysis_risk_profile"],
            "strategy": "swing",
            "max_leverage": main_config["max_leverage"],
        },
        "ranked_candidates": ranked_candidates,
        "blocked_candidates": blocked_candidates,
        "candidate_count": len(ranked_candidates) + len(blocked_candidates),
        "screenable_count": len(ranked_candidates),
        "blocked_count": len(blocked_candidates),
        "analysis_errors": analysis_errors,
        "analysis_diagnostics": analysis_diagnostics,
        "benchmark_source": benchmark_source,
        "account_preflight_required": True,
        "execution_authorized": False,
        "note": (
            "Main-account analysis is independent of demo sessions. This scan does not "
            "read or reserve funds, verify personal delegation, or create an exchange order. "
            "A fresh account, delegation, liquidity, balance and order-book preflight plus "
            "manual approval is required before any future order path."
        ),
    }


@router.post("/main/preflight")
def preflight_main_account_candidate(
    body: MainAccountPreflightRequest,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Check fresh account, delegation and capacity constraints; never places an order."""
    rate_limit_for(request, "trading_bot_main_preflight_ip", limit=4, window_sec=3600)
    rate_limit_user(request, "trading_bot_main_preflight_user", user.id, limit=2, window_sec=60)

    from core.contracts import TIMEFRAME_SPECS
    from services.trading_bot_main_preflight import (
        MainAccountPreflightError,
        build_main_account_preflight,
    )

    settings_row = session.exec(
        _select(TradingBotMainSettings).where(
            TradingBotMainSettings.user_id == user.id
        )
    ).first()
    if settings_row is None:
        raise HTTPException(status_code=409, detail="main_settings_required")
    try:
        stored = json.loads(settings_row.settings_json or "{}")
        if not isinstance(stored, dict):
            raise ValueError("invalid_main_settings_storage")
        main_config = normalize_main_trading_settings(
            stored,
            is_admin=bool(user.is_admin),
            valid_timeframes=set(TIMEFRAME_SPECS),
        )
    except (TypeError, ValueError, json.JSONDecodeError, MainTradingSettingsError):
        raise HTTPException(status_code=409, detail="main_settings_require_review") from None

    try:
        available_markets = available_nobitex_margin_symbols(
            _fresh_main_margin_market_catalog(session, user.id)
        )
    except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
        _raise_credential_error(exc)
    except (NobitexMarketDataError, OpportunityPreferencesError, ValueError, TypeError):
        raise HTTPException(status_code=503, detail="main_market_universe_unavailable") from None
    market_row = next(
        (row for row in available_markets if row.get("symbol") == body.market_symbol),
        None,
    )
    if market_row is None:
        raise HTTPException(status_code=409, detail="main_market_selection_requires_update")

    try:
        client = build_exchange_client_for_user(session, user_id=user.id)
        session.close()
        margin_wallet = client.list_wallets("margin")
        positions = client.list_positions(status="active")
        past_positions = client.list_positions(status="past", dst_currency="usdt")
        delegation = client.get_delegation_limit(body.market_symbol)
        open_orders = client.get_open_order_count("margin")
        result = build_main_account_preflight(
            market=market_row,
            direction=body.direction,
            leverage=body.leverage,
            settings=main_config,
            margin_wallet_payload=margin_wallet,
            positions_payload=positions,
            past_positions_payload=past_positions,
            delegation_payload=delegation,
            open_margin_orders=open_orders,
        )
        mark_nobitex_verified(session, user_id=user.id)
    except MainAccountPreflightError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
        _raise_credential_error(exc)
    except Exception:
        logger.error(
            "[TradingBot] Main account preflight failed (user_id=%s, symbol=%s)",
            user.id, body.market_symbol,
        )
        raise HTTPException(status_code=502, detail="main_account_preflight_unavailable") from None

    return {
        "ok": True,
        "preflight_at": datetime.now(timezone.utc).isoformat(),
        "preflight": result,
        "execution_authorized": False,
        "live_order_submitted": False,
    }


@router.post("/main/risk-preview")
def preview_main_account_risk(
    body: MainRiskPreviewRequest,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Re-analyze one candidate and calculate a read-only account-backed risk estimate."""
    if not getattr(request.state, "_main_order_prepare_internal", False):
        rate_limit_for(request, "trading_bot_main_risk_preview_ip", limit=3, window_sec=3600)
        rate_limit_user(request, "trading_bot_main_risk_preview_user", user.id, limit=1, window_sec=60)

    from core.contracts import TIMEFRAME_SPECS
    from services.trading_bot_main_preflight import (
        MainAccountPreflightError,
        build_main_account_preflight,
    )
    from services.trading_bot_main_risk import (
        MainTradingRiskError,
        calculate_main_position_risk,
    )
    from services.trading_bot_paper_orderbook import (
        PaperOrderBookError,
        fetch_nobitex_paper_orderbook,
        simulate_depth_fill,
    )
    from services.trading_bot_signal_provider import analyze_bot_symbol

    settings_row = session.exec(
        _select(TradingBotMainSettings).where(
            TradingBotMainSettings.user_id == user.id
        )
    ).first()
    if settings_row is None:
        raise HTTPException(status_code=409, detail="main_settings_required")
    try:
        stored = json.loads(settings_row.settings_json or "{}")
        if not isinstance(stored, dict):
            raise ValueError("invalid_main_settings_storage")
        main_config = normalize_main_trading_settings(
            stored,
            is_admin=bool(user.is_admin),
            valid_timeframes=set(TIMEFRAME_SPECS),
        )
    except (TypeError, ValueError, json.JSONDecodeError, MainTradingSettingsError):
        raise HTTPException(status_code=409, detail="main_settings_require_review") from None
    if body.timeframe not in main_config["timeframes"]:
        raise HTTPException(status_code=422, detail="main_timeframe_not_selected")
    if body.market_symbol not in main_config["symbols"]:
        raise HTTPException(status_code=422, detail="main_symbol_not_selected")
    if main_config["direction"] not in {"both", body.direction}:
        raise HTTPException(status_code=422, detail="main_direction_not_selected")

    try:
        available_markets = available_nobitex_margin_symbols(
            _fresh_main_margin_market_catalog(session, user.id)
        )
    except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
        _raise_credential_error(exc)
    except (NobitexMarketDataError, OpportunityPreferencesError, ValueError, TypeError):
        raise HTTPException(status_code=503, detail="main_market_universe_unavailable") from None
    market_row = next(
        (row for row in available_markets if row.get("symbol") == body.market_symbol),
        None,
    )
    if market_row is None:
        raise HTTPException(status_code=409, detail="main_market_selection_requires_update")
    if market_row.get("buy_enabled" if body.direction == "long" else "sell_enabled") is not True:
        raise HTTPException(status_code=409, detail="main_market_side_disabled")

    try:
        from services.trading_bot_paper_market_data import (
            PaperMarketDataError,
            get_latest_closed_nobitex_candle,
        )
        try:
            get_latest_closed_nobitex_candle(
                body.market_symbol,
                body.timeframe,
                now=datetime.now(timezone.utc),
                max_stale_intervals=2,
            )
        except PaperMarketDataError as exc:
            raise HTTPException(status_code=409, detail="main_market_data_stale_or_unavailable") from exc

        analysis = analyze_bot_symbol(
            market_row["ticker"],
            timeframes=(body.timeframe,),
            risk_profile=main_config["analysis_risk_profile"],
            strategy="swing",
        )
        candidates = analysis.get("candidates") if isinstance(analysis, dict) else None
        candidate = next(
            (
                row for row in candidates or []
                if isinstance(row, dict)
                and row.get("timeframe") == body.timeframe
                and row.get("direction") == body.direction
                and row.get("source") == "nobitex"
                and row.get("market_type") == "futures"
                and row.get("risk_profile") == main_config["analysis_risk_profile"]
                and row.get("strategy") == "swing"
                and row.get("is_worthwhile") is True
                and row.get("timeframe_viable") is not False
                and row.get("execution_authorized") is False
            ),
            None,
        )
        if candidate is None:
            raise HTTPException(status_code=409, detail="main_candidate_no_longer_valid")

        client = build_exchange_client_for_user(session, user_id=user.id)
        session.close()
        margin_wallet = client.list_wallets("margin")
        positions = client.list_positions(status="active")
        past_positions = client.list_positions(status="past", dst_currency="usdt")
        delegation = client.get_delegation_limit(body.market_symbol)
        open_orders = client.get_open_order_count("margin")
        account_check = build_main_account_preflight(
            market=market_row,
            direction=body.direction,
            leverage=body.leverage,
            settings=main_config,
            margin_wallet_payload=margin_wallet,
            positions_payload=positions,
            past_positions_payload=past_positions,
            delegation_payload=delegation,
            open_margin_orders=open_orders,
        )
        if not account_check["account_preflight_passed"]:
            raise MainTradingRiskError("main_account_preflight_blocked")

        exchange_side = "buy" if body.direction == "long" else "sell"
        side_limits = delegation["limits"][exchange_side]
        matching = [
            row for row in side_limits
            if isinstance(row, dict)
            and str(row.get("leverage")) == str(body.leverage)
        ]
        if len(matching) != 1:
            raise MainTradingRiskError("main_delegation_limit_unknown")
        delegation_limit = matching[0].get("limit")

        with requests.Session() as public_session:
            market_rules = fetch_public_market_rules(
                session=public_session, symbol=body.market_symbol
            )
        if market_rules.price_step is None:
            raise NobitexMarketRulesError("market_rule_price_step_missing")
        amount_step = market_rules.amount_step
        price_step = market_rules.price_step
        adverse_price_rounding = "up" if body.direction == "long" else "down"
        reference_entry = round_price_to_step(
            candidate["price"], price_step, direction=adverse_price_rounding
        )
        stop_reference = round_price_to_step(
            candidate["stop_loss"], price_step, direction=adverse_price_rounding
        )
        raw_targets = candidate.get("take_profit_levels")
        if isinstance(raw_targets, list):
            rounded_targets = []
            for index, item in enumerate(raw_targets[:3], start=1):
                raw_price = item.get("price", item.get("value", item.get("target"))) if isinstance(item, dict) else item
                rounded_price = round_price_to_step(
                    raw_price, price_step, direction=adverse_price_rounding
                )
                rounded_targets.append(
                    {**item, "price": str(rounded_price)}
                    if isinstance(item, dict)
                    else str(rounded_price)
                )
        else:
            rounded_targets = raw_targets
        fallback_target = candidate.get("take_profit")
        if fallback_target is not None:
            fallback_target = round_price_to_step(
                fallback_target, price_step, direction=adverse_price_rounding
            )

        orderbook = fetch_nobitex_paper_orderbook(market_row["ticker"], depth=20)
        orderbook_age_seconds = (
            datetime.now(timezone.utc) - orderbook.observed_at
        ).total_seconds()
        if orderbook_age_seconds < 0 or orderbook_age_seconds > 8:
            raise PaperOrderBookError("main_orderbook_stale")
        entry_order_side = "buy" if body.direction == "long" else "sell"
        exit_order_side = "sell" if body.direction == "long" else "buy"
        configured_slippage = Decimal(main_config["slippage_rate"])
        effective_entry_slippage = configured_slippage
        effective_exit_slippage = configured_slippage
        visible_entry_levels = orderbook.asks if entry_order_side == "buy" else orderbook.bids
        visible_exit_levels = orderbook.bids if exit_order_side == "sell" else orderbook.asks
        visible_entry_depth_quantity = sum(
            (level[1] for level in visible_entry_levels), Decimal("0")
        )
        visible_exit_depth_quantity = sum(
            (level[1] for level in visible_exit_levels), Decimal("0")
        )
        # Never size against 100% of either displayed side; retain 80% headroom.
        entry_depth_quantity_cap = visible_entry_depth_quantity * Decimal("0.20")
        exit_depth_quantity_cap = visible_exit_depth_quantity * Decimal("0.20")
        depth_quantity_cap = min(entry_depth_quantity_cap, exit_depth_quantity_cap)
        if entry_depth_quantity_cap <= 0:
            raise MainTradingRiskError("main_orderbook_depth_insufficient")
        if exit_depth_quantity_cap <= 0:
            raise MainTradingRiskError("main_exit_orderbook_depth_insufficient")
        risk_preview = None
        entry_depth_fill = None
        exit_depth_fill = None
        exit_limit_price = (
            stop_reference * (Decimal("1") - configured_slippage)
            if body.direction == "long"
            else stop_reference * (Decimal("1") + configured_slippage)
        )

        # Re-size and re-walk both sides until entry and stop-exit depth agree
        # with the fee/slippage assumptions used by the risk calculation.
        for _attempt in range(5):
            risk_preview = calculate_main_position_risk(
                settings=main_config,
                market=market_row,
                direction=body.direction,
                leverage=body.leverage,
                entry_price=reference_entry,
                stop_loss=stop_reference,
                take_profit_levels=rounded_targets,
                fallback_take_profit=fallback_target,
                free_margin_usdt=account_check["free_margin_usdt"],
                committed_margin_usdt=account_check["committed_position_collateral_usdt"],
                delegation_limit=delegation_limit,
                open_positions=account_check["open_positions"],
                open_orders=account_check["open_margin_orders"],
                entry_slippage_rate=effective_entry_slippage,
                exit_slippage_rate=effective_exit_slippage,
                max_quantity=depth_quantity_cap,
                quantity_step=amount_step,
            )
            entry_depth_fill = simulate_depth_fill(
                orderbook,
                side=entry_order_side,
                quantity=risk_preview["quantity"],
            )
            if not entry_depth_fill.complete:
                if entry_depth_fill.filled_quantity <= 0:
                    raise MainTradingRiskError("main_orderbook_depth_insufficient")
                depth_quantity_cap = min(
                    depth_quantity_cap,
                    entry_depth_fill.filled_quantity * Decimal("0.80"),
                )
                continue
            if entry_depth_fill.average_price is None:
                raise MainTradingRiskError("main_orderbook_depth_insufficient")

            observed_entry_slippage = max(
                Decimal("0"),
                (
                    (entry_depth_fill.average_price - reference_entry) / reference_entry
                    if entry_order_side == "buy"
                    else (reference_entry - entry_depth_fill.average_price) / reference_entry
                ),
            )
            if observed_entry_slippage > effective_entry_slippage:
                effective_entry_slippage = observed_entry_slippage
                continue

            exit_depth_fill = simulate_depth_fill(
                orderbook,
                side=exit_order_side,
                quantity=risk_preview["quantity"],
                limit_price=exit_limit_price,
            )
            if not exit_depth_fill.complete:
                if exit_depth_fill.filled_quantity <= 0:
                    raise MainTradingRiskError("main_exit_orderbook_depth_insufficient")
                depth_quantity_cap = min(
                    depth_quantity_cap,
                    exit_depth_fill.filled_quantity * Decimal("0.80"),
                )
                continue
            if exit_depth_fill.average_price is None:
                raise MainTradingRiskError("main_exit_orderbook_depth_insufficient")

            observed_exit_slippage = max(
                Decimal("0"),
                (
                    (stop_reference - exit_depth_fill.average_price) / stop_reference
                    if exit_order_side == "sell"
                    else (exit_depth_fill.average_price - stop_reference) / stop_reference
                ),
            )
            # Keep the configured adverse exit-slippage assumption in the risk
            # model; the observed stop-side VWAP is evidence, not a reason to
            # reduce the conservative cost assumption before a real trigger.
            if observed_exit_slippage > configured_slippage:
                raise MainTradingRiskError("main_exit_orderbook_slippage_exceeded")
            break
        else:
            raise MainTradingRiskError("main_orderbook_slippage_not_converged")

        if (
            risk_preview is None
            or entry_depth_fill is None
            or exit_depth_fill is None
            or not entry_depth_fill.complete
            or not exit_depth_fill.complete
        ):
            raise MainTradingRiskError("main_orderbook_depth_insufficient")

        observed_entry_slippage = max(
            Decimal("0"),
            (
                (entry_depth_fill.average_price - reference_entry) / reference_entry
                if entry_order_side == "buy"
                else (reference_entry - entry_depth_fill.average_price) / reference_entry
            ),
        )
        observed_exit_slippage = max(
            Decimal("0"),
            (
                (stop_reference - exit_depth_fill.average_price) / stop_reference
                if exit_order_side == "sell"
                else (exit_depth_fill.average_price - stop_reference) / stop_reference
            ),
        )
        final_quantity = Decimal(risk_preview["quantity"])
        if final_quantity % amount_step != 0:
            raise MainTradingRiskError("main_quantity_precision_not_satisfied")
        if Decimal(risk_preview["notional_usdt"]) < USER_OBSERVED_MARGIN_MIN_NOTIONAL_USDT:
            raise MainTradingRiskError("main_margin_notional_below_minimum")

        risk_preview.update({
            "exchange_quantity_precision_checked": True,
            "exchange_price_precision_checked": True,
            "exchange_amount_step": format(amount_step, "f"),
            "exchange_price_step": format(price_step, "f"),
            "rounded_entry_price_reference": format(reference_entry, "f"),
            "rounded_stop_loss_reference": format(stop_reference, "f"),
            "order_minimum_notional_usdt": format(USER_OBSERVED_MARGIN_MIN_NOTIONAL_USDT, "f"),
            "order_minimum_passed": True,
            "order_book_checked": True,
            "entry_depth_checked": True,
            "exit_depth_checked": True,
            "order_book_depth_complete": True,
            "entry_average_fill_price": format(entry_depth_fill.average_price, "f"),
            "entry_depth_filled_quantity": format(entry_depth_fill.filled_quantity, "f"),
            "entry_depth_levels_consumed": entry_depth_fill.levels_consumed,
            "entry_depth_slippage_pct_vs_mid": format(entry_depth_fill.slippage_pct_vs_mid, "f"),
            "observed_entry_slippage_rate": format(observed_entry_slippage, "f"),
            "entry_slippage_exceeds_setting": observed_entry_slippage > configured_slippage,
            "exit_average_fill_price": format(exit_depth_fill.average_price, "f"),
            "exit_depth_filled_quantity": format(exit_depth_fill.filled_quantity, "f"),
            "exit_depth_levels_consumed": exit_depth_fill.levels_consumed,
            "exit_depth_slippage_pct_vs_mid": format(exit_depth_fill.slippage_pct_vs_mid, "f"),
            "exit_depth_limit_price": format(exit_limit_price, "f"),
            "observed_exit_slippage_rate": format(observed_exit_slippage, "f"),
            "orderbook_mid_price": format(orderbook.mid, "f"),
            "orderbook_best_bid": format(orderbook.best_bid, "f"),
            "orderbook_best_ask": format(orderbook.best_ask, "f"),
            "orderbook_spread_pct": format(orderbook.spread_pct, "f"),
            "orderbook_observed_at": orderbook.observed_at.isoformat(),
            "orderbook_age_ms": int(orderbook_age_seconds * 1000),
            "depth_limited": Decimal(risk_preview["quantity"]) >= depth_quantity_cap,
            "visible_entry_depth_quantity": format(visible_entry_depth_quantity, "f"),
            "visible_exit_depth_quantity": format(visible_exit_depth_quantity, "f"),
            "max_visible_depth_utilization_pct": "20",
            "daily_loss_guard_checked": True,
            "daily_realized_loss_usdt": account_check["daily_realized_loss_usdt"],
            "daily_loss_limit_usdt": account_check["daily_loss_limit_usdt"],
            "daily_loss_remaining_usdt": account_check["daily_loss_remaining_usdt"],
            "final_risk_checked": False,
            "ready_for_manual_review": False,
            "disclaimer": (
                "عمق ورود و خروج بر اساس یک snapshot تازه از دفتر سفارش و با سقف استفاده ۲۰٪ بررسی شده است؛ "
                "قیمت و عمق لحظه تأیید می‌تواند تغییر کند. این پیش‌نمایش مجوز سفارش نیست و اجرای زنده "
                "همچنان غیرفعال است."
            ),
        })

        # Finalize the risk gate only after the rounded exchange amount, both
        # depth walks, daily-loss headroom and fee-inclusive stop budget agree.
        quantity = Decimal(risk_preview["quantity"])
        entry_depth_quantity = Decimal(risk_preview["entry_depth_filled_quantity"])
        exit_depth_quantity = Decimal(risk_preview["exit_depth_filled_quantity"])
        risk_budget = Decimal(risk_preview["risk_budget_usdt"])
        stop_risk = Decimal(risk_preview["estimated_stop_loss_usdt"])
        daily_remaining = Decimal(account_check["daily_loss_remaining_usdt"])
        margin_required = Decimal(risk_preview["margin_required_usdt"])
        margin_cap = Decimal(risk_preview["margin_cap_for_trade_usdt"])
        notional = Decimal(risk_preview["notional_usdt"])
        actual_depth_utilization = max(
            quantity / visible_entry_depth_quantity * Decimal("100"),
            quantity / visible_exit_depth_quantity * Decimal("100"),
        )
        final_checks = {
            "account_preflight_passed": account_check["account_preflight_passed"] is True,
            "daily_loss_guard_checked": risk_preview["daily_loss_guard_checked"] is True,
            "daily_loss_headroom_passed": stop_risk <= daily_remaining,
            "entry_depth_complete": entry_depth_fill.complete and entry_depth_quantity == quantity,
            "exit_depth_complete": exit_depth_fill.complete and exit_depth_quantity == quantity,
            "amount_precision_passed": quantity > 0 and quantity % amount_step == 0,
            "price_precision_passed": (
                reference_entry % price_step == 0
                and stop_reference % price_step == 0
                and all(
                    Decimal(str(item.get("price") if isinstance(item, dict) else item)) % price_step == 0
                    for item in rounded_targets
                )
            ),
            "minimum_notional_passed": notional >= USER_OBSERVED_MARGIN_MIN_NOTIONAL_USDT,
            "margin_cap_passed": margin_required <= margin_cap,
            "stop_risk_within_budget": stop_risk <= risk_budget,
            "depth_utilization_within_cap": actual_depth_utilization <= Decimal("20"),
            "orderbook_fresh": 0 <= orderbook_age_seconds <= 8,
        }
        if not all(final_checks.values()):
            raise MainTradingRiskError("main_final_risk_checks_failed")
        risk_preview.update({
            "actual_max_depth_utilization_pct": format(actual_depth_utilization, "f"),
            "final_risk_checks": final_checks,
            "final_risk_checked": True,
            "ready_for_manual_review": True,
            "disclaimer": (
                "پیش‌بررسی حساب، دقت قیمت و مقدار، حداقل سفارش، عمق ورود و خروج و بودجه زیان تا حد داده‌های فعلی بررسی شده‌اند. "
                "هزینه تمدید/فاندینگ در این برآورد وارد نشده و قیمت/موجودی هنگام تأیید باید دوباره بررسی شود. "
                "این نتیجه فقط برای بازبینی دستی است و مجوز ارسال سفارش نیست."
            ),
        })
        mark_nobitex_verified(session, user_id=user.id)
    except HTTPException:
        raise
    except (MainAccountPreflightError, MainTradingRiskError, PaperOrderBookError, NobitexMarketRulesError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
        _raise_credential_error(exc)
    except Exception:
        logger.error(
            "[TradingBot] Main risk preview failed (user_id=%s, symbol=%s, timeframe=%s)",
            user.id, body.market_symbol, body.timeframe,
        )
        raise HTTPException(status_code=502, detail="main_risk_preview_unavailable") from None

    return {
        "ok": True,
        "preview_at": datetime.now(timezone.utc).isoformat(),
        "candidate": candidate,
        "account_preflight": account_check,
        "risk_preview": risk_preview,
        "market_daily_position_fee_rate": market_row.get("daily_position_fee_rate"),
        "execution_authorized": False,
        "live_order_submitted": False,
        "funds_reserved": False,
    }



@router.post("/main/orders/prepare")
def prepare_main_order_review(
    body: MainRiskPreviewRequest,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Persist a read-only review snapshot; this endpoint cannot authorize or submit."""
    rate_limit_for(request, "trading_bot_main_order_prepare_ip", limit=3, window_sec=3600)
    rate_limit_user(request, "trading_bot_main_order_prepare_user", user.id, limit=1, window_sec=60)
    idempotency_key = str(request.headers.get("Idempotency-Key") or "").strip()
    if not idempotency_key:
        raise HTTPException(status_code=400, detail="idempotency_key_required")

    request.state._main_order_prepare_internal = True
    try:
        preview = preview_main_account_risk(body, request, user, session)
    finally:
        try:
            del request.state._main_order_prepare_internal
        except AttributeError:
            pass
    candidate = preview.get("candidate") if isinstance(preview, dict) else None
    risk = preview.get("risk_preview") if isinstance(preview, dict) else None
    if not isinstance(candidate, dict) or not isinstance(risk, dict):
        raise HTTPException(status_code=502, detail="main_risk_preview_unavailable")
    if risk.get("final_risk_checked") is not True or risk.get("ready_for_manual_review") is not True:
        raise HTTPException(status_code=409, detail="main_final_risk_review_not_ready")

    candidate_fields = (
        "price", "stop_loss", "take_profit", "take_profit_levels",
        "timeframe", "direction", "strategy", "risk_profile",
    )
    risk_fields = (
        "quantity", "quantity_currency", "notional_usdt", "risk_budget_usdt",
        "margin_cap_for_trade_usdt", "entry_average_fill_price",
        "entry_depth_filled_quantity", "entry_depth_levels_consumed",
        "margin_required_usdt", "estimated_stop_loss_usdt",
        "estimated_risk_budget_utilization_pct", "take_profit_estimates",
        "orderbook_best_bid", "orderbook_best_ask", "orderbook_spread_pct",
        "orderbook_observed_at", "orderbook_age_ms",
        "entry_slippage_rate", "exit_slippage_rate",
        "entry_average_fill_price", "entry_depth_filled_quantity",
        "entry_depth_levels_consumed", "entry_depth_slippage_pct_vs_mid",
        "observed_entry_slippage_rate", "exit_average_fill_price",
        "exit_depth_filled_quantity", "exit_depth_levels_consumed",
        "exit_depth_slippage_pct_vs_mid", "exit_depth_limit_price",
        "observed_exit_slippage_rate", "visible_entry_depth_quantity",
        "visible_exit_depth_quantity", "depth_limited",
        "max_visible_depth_utilization_pct",
        "fee_rate_per_side", "exchange_quantity_precision_checked", "exchange_price_precision_checked",
        "exchange_amount_step", "exchange_price_step", "rounded_entry_price_reference",
        "rounded_stop_loss_reference", "order_minimum_notional_usdt", "order_minimum_passed",
        "entry_depth_checked", "exit_depth_checked",
        "daily_loss_guard_checked", "daily_realized_loss_usdt",
        "daily_loss_limit_usdt", "daily_loss_remaining_usdt",
        "final_risk_checked", "final_risk_checks", "actual_max_depth_utilization_pct",
        "ready_for_manual_review",
        "execution_authorized", "live_order_submitted", "funds_reserved",
    )
    review_payload = {
        "market_symbol": body.market_symbol,
        "timeframe": body.timeframe,
        "direction": body.direction,
        "leverage": str(body.leverage),
        "candidate": {key: candidate.get(key) for key in candidate_fields if key in candidate},
        "risk_preview": {key: risk.get(key) for key in risk_fields if key in risk},
        "account_preflight_passed": bool(
            isinstance(preview.get("account_preflight"), dict)
            and preview["account_preflight"].get("account_preflight_passed") is True
        ),
        "checks": {
            "entry_depth_checked": risk.get("entry_depth_checked") is True,
            "exit_depth_checked": risk.get("exit_depth_checked") is True,
            "final_risk_checked": risk.get("final_risk_checked") is True,
            "ready_for_manual_review": risk.get("ready_for_manual_review") is True,
            "execution_authorized": False,
            "live_order_submitted": False,
        },
    }
    try:
        stable_reference = "tm-" + hashlib.sha256(
            f"{user.id}:{idempotency_key}".encode("utf-8")
        ).hexdigest()[:32]
        order, created = create_review_draft_main_order(
            session,
            user_id=user.id,
            idempotency_key=idempotency_key,
            client_reference=stable_reference,
            market_symbol=body.market_symbol,
            timeframe=body.timeframe,
            direction=body.direction,
            leverage=str(body.leverage),
            review_payload=review_payload,
        )
        session.commit()
    except MainOrderLedgerError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except Exception:
        session.rollback()
        logger.error("[TradingBot] Main order review persistence failed (user_id=%s)", user.id)
        raise HTTPException(status_code=500, detail="main_order_review_persistence_failed") from None

    return {
        "ok": True,
        "order_id": order.id,
        "client_reference": order.client_reference,
        "state": order.state,
        "created": created,
        "review": review_payload,
        "execution_authorized": False,
        "live_order_submitted": False,
        "confirmation_available": False,
    }


@router.get("/main/orders")
def list_main_order_history(
    request: Request,
    limit: int = 20,
    offset: int = 0,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """List only the authenticated user's bot-owned main orders; omit raw exchange payloads."""
    rate_limit_for(request, "trading_bot_main_order_list_ip", limit=60, window_sec=3600)
    rate_limit_user(request, "trading_bot_main_order_list_user", user.id, limit=30, window_sec=60)
    try:
        orders, has_more = list_user_main_orders(
            session,
            user_id=int(user.id),
            limit=limit,
            offset=offset,
        )
    except MainOrderLedgerError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None

    serialized: list[dict[str, Any]] = []
    for order in orders:
        try:
            raw_pairs = json.loads(order.exit_orders_json or "[]")
            if not isinstance(raw_pairs, list):
                raw_pairs = []
        except (TypeError, ValueError, json.JSONDecodeError):
            raw_pairs = []
        exit_protection = []
        for pair in raw_pairs:
            if not isinstance(pair, dict):
                continue
            order_ids = pair.get("exchange_order_ids")
            exit_protection.append({
                "target": pair.get("target"),
                "amount": pair.get("amount"),
                "take_profit_price": pair.get("take_profit_price") or pair.get("price"),
                "stop_price": pair.get("stop_price") or pair.get("stopPrice"),
                "stop_limit_price": pair.get("stop_limit_price") or pair.get("stopLimitPrice"),
                "state": pair.get("state"),
                "exchange_order_ids": order_ids if isinstance(order_ids, list) else [],
                "failure_code": pair.get("failure_code"),
            })
        serialized.append({
            "ledger_order_id": order.id,
            "market_symbol": order.market_symbol,
            "timeframe": order.timeframe,
            "direction": order.direction,
            "leverage": order.leverage,
            "state": order.state,
            "entry_order_id": order.entry_order_id,
            "position_id": order.position_id,
            "last_error_code": order.last_error_code,
            "exit_protection": exit_protection,
            "created_at": order.created_at.isoformat() if order.created_at else None,
            "submitted_at": order.submitted_at.isoformat() if order.submitted_at else None,
            "last_reconciled_at": order.last_reconciled_at.isoformat() if order.last_reconciled_at else None,
            "updated_at": order.updated_at.isoformat() if order.updated_at else None,
        })
    next_offset = offset + len(serialized) if has_more else None
    return {
        "ok": True,
        "orders": serialized,
        "limit": limit,
        "offset": offset,
        "next_offset": next_offset,
        "has_more": has_more,
        "read_only": True,
        "execution_authorized": False,
    }


@router.get("/main/orders/{order_id}")
def get_main_order_review(
    order_id: int,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Return a user's own review snapshot and audit events; never returns token hashes."""
    rate_limit_for(request, "trading_bot_main_order_read_ip", limit=30, window_sec=3600)
    rate_limit_user(request, "trading_bot_main_order_read_user", user.id, limit=20, window_sec=60)
    try:
        order = get_user_main_order(session, order_id=order_id, user_id=user.id)
    except MainOrderLedgerError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    if order is None:
        raise HTTPException(status_code=404, detail="main_order_not_found")
    try:
        review_payload = json.loads(order.request_json or "{}")
        if not isinstance(review_payload, dict):
            raise ValueError("invalid_review_payload")
    except (TypeError, ValueError, json.JSONDecodeError):
        raise HTTPException(status_code=500, detail="main_order_review_unavailable") from None
    events = session.exec(
        select(TradingBotMainOrderEvent)
        .where(
            TradingBotMainOrderEvent.order_id == order.id,
            TradingBotMainOrderEvent.user_id == user.id,
        )
        .order_by(TradingBotMainOrderEvent.id.asc())
    ).all()
    confirmation_expiry = order.confirmation_expires_at
    if confirmation_expiry is not None and confirmation_expiry.tzinfo is None:
        confirmation_expiry = confirmation_expiry.replace(tzinfo=timezone.utc)
    return {
        "ok": True,
        "order_id": order.id,
        "client_reference": order.client_reference,
        "market_symbol": order.market_symbol,
        "timeframe": order.timeframe,
        "direction": order.direction,
        "leverage": order.leverage,
        "state": order.state,
        "review": review_payload,
        "events": [
            {"type": event.event_type, "created_at": event.created_at.isoformat()}
            for event in events
        ],
        "execution_authorized": False,
        "live_order_submitted": False,
        "confirmation_available": bool(
            order.state == "awaiting_confirmation"
            and order.confirmation_hash
            and confirmation_expiry
            and confirmation_expiry > datetime.now(timezone.utc)
        ),
    }



@router.post("/main/orders/{order_id}/confirm")
def confirm_main_order_review(
    order_id: int,
    body: MainOrderConfirmationRequest,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Record the user's one-time confirmation after a fresh risk recheck; never sends an order."""
    rate_limit_for(request, "trading_bot_main_order_confirm_ip", limit=3, window_sec=3600)
    rate_limit_user(request, "trading_bot_main_order_confirm_user", user.id, limit=1, window_sec=60)
    try:
        order = get_user_main_order(session, order_id=order_id, user_id=user.id)
    except MainOrderLedgerError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    if order is None:
        raise HTTPException(status_code=404, detail="main_order_not_found")
    if order.state != "awaiting_confirmation":
        raise HTTPException(status_code=409, detail="main_order_not_confirmable")
    try:
        saved_review = json.loads(order.request_json or "{}")
        if not isinstance(saved_review, dict):
            raise ValueError("invalid_review")
    except (TypeError, ValueError, json.JSONDecodeError):
        raise HTTPException(status_code=409, detail="main_order_review_unavailable") from None

    preview_body = MainRiskPreviewRequest(
        market_symbol=order.market_symbol,
        timeframe=order.timeframe,
        direction=order.direction,
        leverage=Decimal(order.leverage),
    )
    request.state._main_order_prepare_internal = True
    try:
        fresh_preview = preview_main_account_risk(preview_body, request, user, session)
    finally:
        try:
            del request.state._main_order_prepare_internal
        except AttributeError:
            pass
    fresh_candidate = fresh_preview.get("candidate") if isinstance(fresh_preview, dict) else None
    fresh_risk = fresh_preview.get("risk_preview") if isinstance(fresh_preview, dict) else None
    saved_candidate = saved_review.get("candidate")
    saved_risk = saved_review.get("risk_preview")
    if (
        not isinstance(fresh_candidate, dict)
        or not isinstance(fresh_risk, dict)
        or not isinstance(saved_candidate, dict)
        or not isinstance(saved_risk, dict)
        or fresh_risk.get("final_risk_checked") is not True
        or fresh_risk.get("ready_for_manual_review") is not True
    ):
        raise HTTPException(status_code=409, detail="main_final_risk_review_not_ready")

    candidate_keys = (
        "price", "stop_loss", "take_profit", "take_profit_levels",
        "timeframe", "direction", "strategy", "risk_profile",
    )
    risk_keys = (
        "quantity", "notional_usdt", "margin_required_usdt",
        "estimated_stop_loss_usdt", "risk_budget_usdt",
        "rounded_entry_price_reference", "rounded_stop_loss_reference",
        "exchange_amount_step", "exchange_price_step",
        "entry_average_fill_price", "exit_average_fill_price",
        "take_profit_estimates", "final_risk_checks",
    )
    if any(saved_candidate.get(key) != fresh_candidate.get(key) for key in candidate_keys):
        raise HTTPException(status_code=409, detail="main_review_candidate_changed")
    if any(saved_risk.get(key) != fresh_risk.get(key) for key in risk_keys):
        raise HTTPException(status_code=409, detail="main_review_risk_changed")

    try:
        confirmed = record_main_order_confirmation(
            session,
            order_id=order.id,
            user_id=user.id,
            confirmation_token=body.confirmation_token.get_secret_value(),
        )
        session.commit()
    except MainOrderLedgerError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except Exception:
        session.rollback()
        logger.error("[TradingBot] Main order confirmation persistence failed (user_id=%s)", user.id)
        raise HTTPException(status_code=500, detail="main_order_confirmation_failed") from None

    return {
        "ok": True,
        "order_id": confirmed.id,
        "state": confirmed.state,
        "confirmation_recorded": True,
        "execution_authorized": False,
        "live_order_submitted": False,
    }



@router.post("/main/orders/{order_id}/reconcile")
def reconcile_main_order_position(
    order_id: int,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Read Nobitex order/position state and persist a fail-closed association only."""
    if not getattr(request.state, "_trademun_internal_entry_reconcile", False):
        rate_limit_for(request, "trading_bot_main_order_reconcile_ip", limit=6, window_sec=3600)
        rate_limit_user(request, "trading_bot_main_order_reconcile_user", user.id, limit=1, window_sec=60)
    try:
        order = get_user_main_order(session, order_id=order_id, user_id=user.id)
    except MainOrderLedgerError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    if order is None:
        raise HTTPException(status_code=404, detail="main_order_not_found")
    if order.state not in {"submitted", "entry_order_remainder_open", "position_open_unprotected", "position_closed_pre_protection", "reconciliation_required"}:
        raise HTTPException(status_code=409, detail="main_order_not_reconcilable")
    if order.entry_order_id is None or order.submitted_at is None:
        raise HTTPException(status_code=409, detail="entry_order_id_unavailable")

    entry_order_id = order.entry_order_id
    market_symbol = order.market_symbol
    direction = order.direction
    submitted_at = order.submitted_at
    if submitted_at.tzinfo is None:
        # SQLite drops timezone metadata; ledger timestamps are always written in UTC.
        submitted_at = submitted_at.replace(tzinfo=timezone.utc)
    base_currency = market_symbol[:-4].lower()
    try:
        client = build_exchange_client_for_user(session, user_id=user.id)
        session.close()
        order_record = client.get_order_by_id(
            entry_order_id, src_currency=base_currency, dst_currency="usdt"
        )
        if not isinstance(order_record, dict):
            raise MainOrderReconciliationError("exchange_order_status_unavailable")
        active_payload = client.list_positions(
            status="active", src_currency=base_currency, dst_currency="usdt"
        )
        active_positions = active_payload.get("positions") if isinstance(active_payload, dict) else None
        if not isinstance(active_positions, list):
            raise MainOrderReconciliationError("active_position_snapshot_unavailable")
        past_payload = client.list_positions(
            status="past", src_currency=base_currency, dst_currency="usdt"
        )
        past_positions = past_payload.get("positions") if isinstance(past_payload, dict) else None
        if not isinstance(past_positions, list):
            raise MainOrderReconciliationError("past_position_snapshot_unavailable")
        known_ids = {
            str(row.get("id"))
            for row in active_positions
            if isinstance(row, dict) and row.get("id") is not None
        }
        combined_positions = active_positions + [
            row for row in past_positions
            if isinstance(row, dict)
            and (row.get("id") is None or str(row.get("id")) not in known_ids)
        ]

        # Uniqueness must be evaluated across active and past positions together;
        # otherwise a matching closed position can be missed when one active
        # candidate is found first.
        reconciliation = reconcile_margin_entry_position(
            exchange_order_id=entry_order_id,
            order=order_record,
            positions=combined_positions,
            market_symbol=market_symbol,
            direction=direction,
            submitted_at=submitted_at,
        )

        order = record_main_order_reconciliation(
            session,
            order_id=order_id,
            user_id=user.id,
            reconciliation=reconciliation,
        )
        session.commit()
    except MainOrderReconciliationError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except MainOrderLedgerError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
        _raise_credential_error(exc)
    except Exception:
        session.rollback()
        logger.error(
            "[TradingBot] Main order reconciliation failed (user_id=%s, order_id=%s)",
            user.id, order_id,
        )
        raise HTTPException(status_code=502, detail="main_order_reconciliation_unavailable") from None

    return {
        "ok": True,
        "order_id": order.id,
        "state": order.state,
        "entry_order_id": order.entry_order_id,
        "position_id": order.position_id,
        "last_reconciled_at": order.last_reconciled_at.isoformat() if order.last_reconciled_at else None,
        "last_error_code": order.last_error_code,
        "execution_authorized": False,
        "live_order_submitted": False,
        "exit_protection_installed": False,
    }


@router.post("/main/orders/{order_id}/reconcile-oco")
def reconcile_main_order_oco(
    order_id: int,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Read all six persisted OCO orders and verify their reservation against the exact Position snapshot."""
    if not getattr(request.state, "_trademun_internal_oco_reconcile", False):
        rate_limit_for(request, "trading_bot_main_oco_reconcile_ip", limit=3, window_sec=3600)
        rate_limit_user(request, "trading_bot_main_oco_reconcile_user", user.id, limit=1, window_sec=60)
    try:
        order = get_user_main_order(session, order_id=order_id, user_id=user.id)
    except MainOrderLedgerError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    if order is None:
        raise HTTPException(status_code=404, detail="main_order_not_found")
    if order.state not in {"protection_installing", "protection_active", "reconciliation_required"}:
        raise HTTPException(status_code=409, detail="main_order_not_ready_for_oco_reconciliation")
    if isinstance(order.position_id, bool) or not isinstance(order.position_id, int) or order.position_id <= 0:
        raise HTTPException(status_code=409, detail="oco_position_id_unavailable")
    if not isinstance(order.market_symbol, str) or not order.market_symbol.endswith("USDT") or len(order.market_symbol) <= 4:
        raise HTTPException(status_code=409, detail="unsupported_oco_market")

    try:
        pairs = json.loads(order.exit_orders_json or "[]")
    except (TypeError, ValueError, json.JSONDecodeError):
        raise HTTPException(status_code=409, detail="invalid_persisted_oco_plan") from None
    targets = ("TP1", "TP2", "TP3")
    if not isinstance(pairs, list) or len(pairs) != 3:
        raise HTTPException(status_code=409, detail="invalid_persisted_oco_plan")

    pair_by_target: dict[str, dict[str, Any]] = {}
    for item in pairs:
        if not isinstance(item, dict):
            raise HTTPException(status_code=409, detail="invalid_persisted_oco_plan")
        target_value = item.get("target")
        if not isinstance(target_value, str) or target_value not in targets or target_value in pair_by_target:
            raise HTTPException(status_code=409, detail="invalid_persisted_oco_plan")
        pair_by_target[target_value] = item
    if set(pair_by_target) != set(targets):
        raise HTTPException(status_code=409, detail="invalid_persisted_oco_plan")

    order_ids_by_target: dict[str, list[int]] = {}
    all_order_ids: set[int] = set()
    for target in targets:
        raw_ids = pair_by_target[target].get("exchange_order_ids")
        if not isinstance(raw_ids, list) or len(raw_ids) != 2:
            raise HTTPException(status_code=409, detail="oco_pair_ids_unavailable")
        normalized_ids: list[int] = []
        for raw_id in raw_ids:
            if isinstance(raw_id, bool):
                raise HTTPException(status_code=409, detail="oco_pair_ids_unavailable")
            try:
                exchange_id = int(raw_id)
            except (TypeError, ValueError):
                raise HTTPException(status_code=409, detail="oco_pair_ids_unavailable") from None
            if exchange_id <= 0 or str(exchange_id) != str(raw_id) or exchange_id in all_order_ids:
                raise HTTPException(status_code=409, detail="oco_pair_ids_unavailable")
            normalized_ids.append(exchange_id)
            all_order_ids.add(exchange_id)
        order_ids_by_target[target] = normalized_ids
    if len(all_order_ids) != 6:
        raise HTTPException(status_code=409, detail="oco_pair_ids_unavailable")

    base_currency = order.market_symbol[:-4].lower()
    position_id = order.position_id
    direction = order.direction
    market_symbol = order.market_symbol
    try:
        exchange_client = build_exchange_client_for_user(session, user_id=user.id)
        session.close()

        # Six exact-id GET lookups use the existing bounded fromId order-list reader.
        exchange_snapshots: dict[str, list[dict[str, Any]]] = {}
        for target in targets:
            rows: list[dict[str, Any]] = []
            for exchange_id in order_ids_by_target[target]:
                snapshot = exchange_client.get_order_by_id(
                    exchange_id,
                    src_currency=base_currency,
                    dst_currency="usdt",
                )
                if not isinstance(snapshot, dict) or str(snapshot.get("id")) != str(exchange_id):
                    raise NobitexApiKeyError("nobitex_order_snapshot_mismatch")
                rows.append(snapshot)
            exchange_snapshots[target] = rows

        position_payload = exchange_client.get_position_status(position_id)
        position_snapshot = (
            position_payload.get("position")
            if isinstance(position_payload, dict) and position_payload.get("status") == "ok"
            else None
        )
        position_verified = False
        position_error_code: str | None = None
        position_verification: dict[str, str] | None = None
        try:
            if not isinstance(position_snapshot, dict):
                raise MainOcoPlanningError("oco_position_snapshot_unavailable")
            has_cancellation_intent = any(
                isinstance(pair, dict) and isinstance(pair.get("cancel_request"), dict)
                for pair in pairs
            )
            if has_cancellation_intent:
                position_verification = verify_main_oco_aggregate_snapshot(
                    position=position_snapshot,
                    expected_position_id=position_id,
                    market_symbol=market_symbol,
                    direction=direction,
                    oco_pairs=pairs,
                    exchange_snapshots=exchange_snapshots,
                )
            else:
                position_verification = verify_main_oco_position_snapshot(
                    position=position_snapshot,
                    expected_position_id=position_id,
                    market_symbol=market_symbol,
                    direction=direction,
                    oco_pairs=pairs,
                )
            position_verified = True
        except MainOcoPlanningError as exc:
            position_error_code = str(exc)

        pair_outcomes: dict[str, str] = {}
        for target in targets:
            order, outcome = reconcile_main_order_oco_pair_snapshot(
                session,
                order_id=order_id,
                user_id=user.id,
                target=target,
                exchange_orders=exchange_snapshots[target],
                position_snapshot_verified=position_verified,
                position_snapshot_error_code=position_error_code,
            )
            pair_outcomes[target] = outcome
        session.commit()
    except MainOrderLedgerError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
        session.rollback()
        _raise_credential_error(exc)
    except Exception:
        session.rollback()
        logger.error(
            "[TradingBot] Main OCO reconciliation failed (user_id=%s, order_id=%s)",
            user.id, order_id,
        )
        raise HTTPException(status_code=502, detail="main_oco_reconciliation_unavailable") from None

    try:
        refreshed_order = get_user_main_order(
            session,
            order_id=order_id,
            user_id=user.id,
        )
    except MainOrderLedgerError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    if refreshed_order is None:
        raise HTTPException(status_code=404, detail="main_order_not_found")
    order = refreshed_order

    return {
        "ok": True,
        "order_id": order.id,
        "state": order.state,
        "position_id": order.position_id,
        "pair_outcomes": pair_outcomes,
        "position_verification": {
            "verified": position_verified,
            "details": position_verification,
            "error_code": position_error_code,
        },
        "execution_authorized": False,
        "live_order_submitted": False,
        "orders_submitted": False,
    }


@router.put("/connection")
def connect_nobitex(
    body: NobitexConnectionRequest,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    rate_limit_for(request, "trading_bot_credential_write_ip", limit=10, window_sec=3600)
    rate_limit_user(request, "trading_bot_credential_write_user", user.id, limit=4, window_sec=3600)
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
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    # Two private wallet-list requests per refresh; stay below Nobitex's
    # documented per-account wallet-list rate limit.
    rate_limit_for(request, "trading_bot_wallets_ip", limit=60, window_sec=120)
    # This is an exchange-account safety budget, so it also applies to admins.
    rate_limit(f"nobitex_wallet_snapshot_account:{user.id}", limit=30, window_sec=120)
    try:
        client = build_exchange_client_for_user(session, user_id=user.id)
        session.close()
        spot_payload = client.list_wallets("spot")
        margin_payload = client.list_wallets("margin")
        raw_wallets = _wallet_snapshot(spot_payload, "spot") + _wallet_snapshot(margin_payload, "margin")
        wallets, wallet_totals_toman = value_wallet_snapshot(raw_wallets)
    except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
        _raise_credential_error(exc)
    except Exception:
        logger.error("[TradingBot] Nobitex wallet snapshot failed (user_id=%s)", user.id)
        raise HTTPException(status_code=502, detail="wallet_snapshot_unavailable") from None
    record_wallet_equity_snapshot(
        session,
        user_id=user.id,
        totals=wallet_totals_toman,
    )
    return {
        "ok": True,
        "provider": "nobitex",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "wallets": wallets,
        "wallet_totals": wallet_totals_toman,
        "wallet_totals_usdt": {key: wallet_totals_toman.get(key) for key in ("spot_usdt", "margin_usdt", "total_usdt", "spot_active_usdt", "margin_active_usdt", "total_active_usdt", "spot_blocked_usdt", "margin_blocked_usdt", "total_blocked_usdt", "spot_usdt_valuation_complete", "margin_usdt_valuation_complete", "usdt_valuation_complete")},
    }


@router.get("/account/positions")
def get_active_margin_positions(
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Return the authenticated user's active margin positions (read-only)."""
    rate_limit_for(request, "trading_bot_positions_ip", limit=60, window_sec=120)
    # Keep a per-exchange-account budget even for admins; this protects Nobitex quotas.
    rate_limit(f"nobitex_margin_positions_account:{user.id}", limit=30, window_sec=120)
    try:
        client = build_exchange_client_for_user(session, user_id=user.id)
        session.close()
        payload = client.list_positions()
        positions = payload.get("positions")
        if not isinstance(positions, list):
            raise TradingBotCredentialError("position_response_unavailable")
        safe_fields = (
            "id", "srcCurrency", "dstCurrency", "side", "status", "marginType",
            "collateral", "leverage", "openedAt", "liquidationPrice", "entryPrice",
            "delegatedAmount", "liability", "totalAsset", "marginRatio",
            "expirationDate",
            "extensionFee", "markPrice", "unrealizedPNL", "unrealizedPNLPercent",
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
                "extensionFee", "markPrice", "unrealizedPNL", "unrealizedPNLPercent",
            ):
                if key in row:
                    row[key] = _safe_wallet_value(row[key])
            row["source"] = "nobitex_external"
            row["attributed_to_trademun"] = False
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
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Return supported USDT margin markets; use account-specific leverage metadata when connected."""
    rate_limit_for(request, "trading_bot_margin_markets_ip", limit=60, window_sec=3600)
    rate_limit_user(request, "trading_bot_margin_markets_user", user.id, limit=12, window_sec=60)

    try:
        catalog = _margin_market_catalog_for_user(session, user.id)
        market_rows = catalog.get("markets")
        if not isinstance(market_rows, list):
            raise NobitexMarketDataError("nobitex_market_metadata_unavailable")
        by_symbol = {
            str(row.get("symbol") or "").upper(): row
            for row in market_rows
            if isinstance(row, dict) and row.get("symbol")
        }
        supported = available_nobitex_margin_symbols(catalog)
        result = []
        for item in supported:
            symbol = item["symbol"]
            public_market = by_symbol.get(symbol)
            if public_market is None:
                continue
            result.append({
                **public_market,
                "symbol": symbol,
                "market_supported": True,
                # Personal delegation is not a paper-mode gate; live execution is separate.
                "user_delegation_verified": False,
                "user_tradeable": None,
                "user_tradeable_sides": [],
                "user_max_leverage_by_side": {"buy": None, "sell": None},
                "delegation_status": "not_required_for_paper",
                "execution_authorized": False,
            })
    except (NobitexMarketDataError, OpportunityPreferencesError):
        raise HTTPException(status_code=502, detail="margin_market_catalog_unavailable") from None
    except Exception:
        logger.error("[TradingBot] Margin market catalog read failed (user_id=%s)", user.id)
        raise HTTPException(status_code=502, detail="margin_market_capabilities_unavailable") from None

    return {
        "ok": True,
        "provider": "nobitex",
        "quote_currency": catalog.get("quote_currency", "USDT"),
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "markets": result,
        "pools": catalog.get("pools", []),
        "pools_count": catalog.get("pools_count", 0),
        "active_pools_count": catalog.get("active_pools_count", 0),
        "pool_snapshot_available": bool(catalog.get("pools")),
        "account_limits_checked_at_entry": False,
        "account_delegation_required_for_paper": False,
        "execution_authorized": False,
    }


@router.delete("/connection")
def disconnect_nobitex(
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    rate_limit_for(request, "trading_bot_credential_revoke_ip", limit=10, window_sec=3600)
    try:
        connection = revoke_nobitex_credential(session, user_id=user.id)
    except Exception:
        logger.error("[TradingBot] Nobitex credential revocation failed (user_id=%s)", user.id)
        raise HTTPException(status_code=500, detail="credential_revocation_failed") from None
    return {"ok": True, "connection": connection}


# ── Paper Trading session controls (simulation only; no exchange order path) ──

from sqlmodel import select as _select
from api.models import TradingBotPaperFill, TradingBotPaperSession, TradingBotPaperPosition, TradingBotPaperEvent, TradingBotPaperCostEvent
from services.trading_bot_paper_cost_ledger import list_user_paper_cost_events
from services.trading_bot_paper_persistence import (
    PaperPersistenceError,
    create_paper_session,
    count_user_paper_positions,
    list_user_paper_positions,
    stop_paper_session,
)
from services.trading_bot_paper_analytics import build_paper_performance_report
from services.trading_bot_paper_risk import (
    PaperRiskError,
    calculate_paper_position_size,
    validate_paper_risk_settings,
)


def _record_paper_api_event(
    db: Session,
    *,
    user_id: int,
    event_type: str,
    payload: dict[str, Any],
    session_id: int | None = None,
) -> None:
    """Best-effort audit for paper lifecycle, configuration and rejected actions; never stores secrets."""
    try:
        db.rollback()
        if session_id is not None:
            active = db.exec(
                _select(TradingBotPaperSession).where(
                    TradingBotPaperSession.id == session_id,
                    TradingBotPaperSession.user_id == user_id,
                ).limit(1)
            ).first()
        else:
            active = db.exec(
                _select(TradingBotPaperSession).where(
                    TradingBotPaperSession.user_id == user_id,
                    TradingBotPaperSession.status == "active",
                ).limit(1)
            ).first()
        if active is None:
            return
        now = datetime.now(timezone.utc)
        event_key = f"api-audit:{event_type}:{active.id}:{uuid4().hex}"
        db.add(TradingBotPaperEvent(
            user_id=user_id,
            session_id=active.id,
            position_id=None,
            event_key=event_key,
            event_type=event_type,
            payload_json=json.dumps(payload, separators=(",", ":"), sort_keys=True),
            created_at=now,
        ))
        db.commit()
    except Exception as audit_exc:
        db.rollback()
        logger.error(
            "[TradingBot] Paper API audit write failed (user_id=%s, event_type=%s, error=%s)",
            user_id, event_type, type(audit_exc).__name__,
        )


class PaperOpportunityPreferencesRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    symbols: list[str] = Field(min_length=1, max_length=10)
    timeframes: list[str] = Field(min_length=1, max_length=3)
    direction: Literal["long", "short", "both"] = "both"
    analysis_risk_profile: Literal["aggressive", "conservative"] = "aggressive"

class PaperOpportunityScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active: bool


class PaperAccountModeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: Literal["paper", "main"]


class PaperSessionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    initial_equity: str | None = Field(default=None, min_length=1, max_length=19, pattern=r"^\d{1,12}(\.\d{1,6})?$")
    initial_equity_mode: Literal["fixed", "wallet_pct"] = "fixed"
    wallet_percentage: str | None = Field(default=None, min_length=1, max_length=8, pattern=r"^\d{1,3}(\.\d{1,4})?$")
    equity_currency: str = Field(default="USDT", pattern="^USDT$")


class PaperCloseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idempotency_key: str = Field(min_length=16, max_length=64, pattern=r"^[A-Za-z0-9._:-]+$")


class PaperAutoEntryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active: bool


class PaperKillSwitchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active: bool


class PaperEntryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    market_symbol: str = Field(min_length=6, max_length=24, pattern=r"^[A-Z0-9_]{2,20}USDT$")
    timeframe: str = Field(pattern=r"^(۱ دقیقه|۵ دقیقه|۱۵ دقیقه|۳۰ دقیقه|۱ ساعت|روزانه)$")
    leverage: Decimal = Field(ge=Decimal("1"), le=Decimal("10"), multiple_of=Decimal("0.5"))
    idempotency_key: str = Field(min_length=16, max_length=64, pattern=r"^[A-Za-z0-9._:-]+$")


class PaperExecutionCostRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fee_rate: str = Field(min_length=1, max_length=16, pattern=r"^\d{1,2}(\.\d{1,8})?$")
    exit_slippage_rate: str = Field(min_length=1, max_length=16, pattern=r"^\d{1,2}(\.\d{1,8})?$")


class PaperRiskSettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    risk_profile: str = Field(pattern="^(conservative|aggressive|high_leverage)$")
    allocation_usdt: str = Field(min_length=1, max_length=24, pattern=r"^\d{1,16}(\.\d{1,8})?$")
    max_margin_per_trade_usdt: str = Field(min_length=1, max_length=24, pattern=r"^\d{1,16}(\.\d{1,8})?$")
    max_margin_per_trade_pct: str | None = Field(default=None, min_length=1, max_length=8, pattern=r"^\d{1,3}(\.\d{1,4})?$")
    max_margin_per_trade_mode: Literal["percentage", "fixed"] | None = None
    risk_per_trade_pct: str = Field(min_length=1, max_length=8, pattern=r"^\d{1,2}(\.\d{1,4})?$")
    max_daily_loss_pct: str = Field(min_length=1, max_length=8, pattern=r"^\d{1,2}(\.\d{1,4})?$")
    max_concurrent_positions: int = Field(ge=1, le=10)
    max_daily_trades: int = Field(ge=1, le=20)
    max_leverage: Decimal = Field(ge=Decimal("1"), le=Decimal("10"), multiple_of=Decimal("0.5"))
    risk_acknowledged: bool = False
    risk_disclaimer_accepted: bool = False
    move_stop_to_breakeven_after_tp1: bool = True


class PaperRiskPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    side: str = Field(pattern="^(long|short)$")
    # Accept JSON number string representations including scientific notation; the
    # Decimal sizing service performs finite/positive and geometry validation.
    entry_price: str = Field(min_length=1, max_length=48)
    stop_loss: str = Field(min_length=1, max_length=48)
    leverage: Decimal = Field(ge=Decimal("1"), le=Decimal("10"), multiple_of=Decimal("0.5"))
    market_symbol: str | None = Field(default=None, min_length=5, max_length=24, pattern=r"^[A-Z0-9]{5,24}$")


def _paper_session_payload(row: TradingBotPaperSession) -> dict[str, Any]:
    try:
        config = json.loads(row.config_json or "{}")
        if not isinstance(config, dict):
            config = {}
        capital_source = config.get("capital_source")
    except (TypeError, ValueError, json.JSONDecodeError):
        config = {}
        capital_source = None
    return {
        "id": row.id,
        "selected_account_mode": config.get("selected_account_mode", "paper"),
        "paper_auto_entry_enabled": (
            row.status == "active"
            and config.get("selected_account_mode", "paper") == "paper"
            and config.get("paper_auto_entry_enabled") is not False
        ),
        "capital_source": capital_source if isinstance(capital_source, dict) else {"mode": "fixed"},
        "provider": row.provider,
        "status": row.status,
        "initial_equity": row.initial_equity,
        "current_equity": row.current_equity,
        "realized_pnl": row.realized_pnl,
        "unrealized_pnl": row.unrealized_pnl,
        "equity_currency": "USDT",
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "stopped_at": row.stopped_at.isoformat() if row.stopped_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "execution_authorized": False,
    }


@router.get("/paper/session")
def get_paper_session(
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    row = session.exec(
        _select(TradingBotPaperSession)
        .where(TradingBotPaperSession.user_id == user.id)
        .order_by(TradingBotPaperSession.started_at.desc())
        .limit(1)
    ).first()
    session_payload = _paper_session_payload(row) if row else None
    if row is not None and session_payload is not None:
        session_payload["open_positions_count"] = len(session.exec(
            _select(TradingBotPaperPosition.id).where(
                TradingBotPaperPosition.user_id == user.id,
                TradingBotPaperPosition.session_id == row.id,
                TradingBotPaperPosition.status == "open",
            )
        ).all())
        session_payload["paper_position_worker_enabled"] = bool(
            settings.TRADING_BOT_PAPER_POSITION_WORKER_ENABLED
        )
        session_payload["paper_auto_entry_worker_enabled"] = _paper_auto_entry_worker_configured()
    return {
        "ok": True,
        "session": session_payload,
        "execution_authorized": False,
    }


@router.put("/paper/account-mode")
def update_paper_account_mode(
    body: PaperAccountModeRequest,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Pause new demo scanning/entries in main mode; open demo positions remain managed by exit workers."""
    rate_limit_for(request, "trading_bot_account_mode_ip", limit=20, window_sec=3600)
    rate_limit_user(request, "trading_bot_account_mode_user", user.id, limit=10, window_sec=3600)
    row = session.exec(
        _select(TradingBotPaperSession).where(
            TradingBotPaperSession.user_id == user.id,
            TradingBotPaperSession.status == "active",
        ).with_for_update().limit(1)
    ).first()
    if row is None:
        return {
            "ok": True,
            "mode": body.mode,
            "persisted": False,
            "paper_auto_entry_enabled": False,
            "execution_authorized": False,
        }
    try:
        config = json.loads(row.config_json or "{}")
        if not isinstance(config, dict):
            raise ValueError("invalid_config")
        config["selected_account_mode"] = body.mode
        if body.mode == "paper":
            # Active Demo sessions resume automatic entries without a second opt-in.
            config["paper_auto_entry_enabled"] = True
        config["mode"] = "paper"
        config["execution_authorized"] = False
        row.config_json = json.dumps(config, separators=(",", ":"), sort_keys=True)
        row.updated_at = datetime.now(timezone.utc)
        session.add(row)
        session.commit()
        session.refresh(row)
    except HTTPException:
        session.rollback()
        raise
    except (ValueError, TypeError, json.JSONDecodeError):
        session.rollback()
        raise HTTPException(status_code=409, detail="paper_session_config_invalid") from None
    _record_paper_api_event(
        session,
        user_id=user.id,
        session_id=row.id,
        event_type="paper_account_mode_changed",
        payload={
            "selected_account_mode": body.mode,
            "paper_auto_entry_enabled": (
                body.mode == "paper" and config.get("paper_auto_entry_enabled") is not False
            ),
            "execution_authorized": False,
        },
    )
    return {
        "ok": True,
        "mode": body.mode,
        "persisted": True,
        "paper_auto_entry_enabled": (
            body.mode == "paper" and config.get("paper_auto_entry_enabled") is not False
        ),
        "execution_authorized": False,
    }


@router.post("/paper/session", status_code=status.HTTP_201_CREATED)
def start_paper_session(
    body: PaperSessionCreateRequest,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    rate_limit_for(request, "trading_bot_paper_session_ip", limit=10, window_sec=3600)
    rate_limit_user(request, "trading_bot_paper_session_user", user.id, limit=3, window_sec=3600)
    capital_source: dict[str, Any] = {"mode": "fixed"}
    initial_equity = body.initial_equity
    if body.initial_equity_mode == "wallet_pct":
        try:
            percentage = Decimal(str(body.wallet_percentage))
        except (InvalidOperation, TypeError, ValueError):
            raise HTTPException(status_code=422, detail="invalid_wallet_percentage") from None
        if not percentage.is_finite() or not Decimal("0.1") <= percentage <= Decimal("100"):
            raise HTTPException(status_code=422, detail="wallet_percentage_out_of_range")
        try:
            client = build_exchange_client_for_user(session, user_id=user.id)
            session.close()
            margin_payload = client.list_wallets("margin")
            raw_wallets = _wallet_snapshot(margin_payload, "margin")
            _, wallet_totals = value_wallet_snapshot(raw_wallets)
        except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
            _raise_credential_error(exc)
        except Exception:
            logger.error("[TradingBot] Paper capital wallet snapshot failed (user_id=%s)", user.id)
            raise HTTPException(status_code=502, detail="wallet_snapshot_unavailable") from None
        if wallet_totals.get("margin_usdt_valuation_complete") != "true" or wallet_totals.get("margin_active_usdt") is None:
            raise HTTPException(status_code=409, detail="margin_wallet_usdt_valuation_incomplete")
        wallet_active_usdt = Decimal(str(wallet_totals["margin_active_usdt"]))
        calculated_equity = wallet_active_usdt * percentage / Decimal("100")
        if not calculated_equity.is_finite() or calculated_equity <= 0:
            raise HTTPException(status_code=409, detail="wallet_available_equity_zero")
        if calculated_equity > Decimal("999999999999.999999"):
            raise HTTPException(status_code=422, detail="wallet_equity_out_of_range")
        calculated_equity = calculated_equity.quantize(Decimal("0.000001"), rounding=ROUND_DOWN)
        if calculated_equity <= 0:
            raise HTTPException(status_code=409, detail="wallet_available_equity_below_precision")
        initial_equity = format(calculated_equity, "f")
        capital_source = {
            "mode": "wallet_pct",
            "wallet_percentage": format(percentage, "f"),
            "wallet_active_balance_usdt": format(wallet_active_usdt, "f"),
            "margin_wallet_active_balance_usdt": format(wallet_active_usdt, "f"),
            "snapshot_at": datetime.now(timezone.utc).isoformat(),
            "valuation_source": "nobitex_read_only_wallet_snapshot",
        }
    else:
        if not body.initial_equity:
            raise HTTPException(status_code=422, detail="initial_equity_required")
        capital_source = {"mode": "fixed"}
    try:
        row = create_paper_session(
            session,
            user_id=user.id,
            provider="nobitex",
            initial_equity=initial_equity,
            config={
                "equity_currency": body.equity_currency,
                "capital_source": capital_source,
                "mode": "paper",
                "selected_account_mode": "paper",
                "paper_auto_entry_enabled": True,
                "execution_authorized": False,
            },
        )
    except PaperPersistenceError as exc:
        code = str(exc)
        if code == "active_paper_session_exists":
            raise HTTPException(status_code=409, detail=code) from None
        raise HTTPException(status_code=422, detail=code) from None
    except Exception:
        logger.error("[TradingBot] Paper session creation failed (user_id=%s)", user.id)
        raise HTTPException(status_code=500, detail="paper_session_creation_failed") from None
    _record_paper_api_event(
        session,
        user_id=user.id,
        session_id=row.id,
        event_type="paper_session_started",
        payload={
            "initial_equity": row.initial_equity,
            "capital_source": capital_source,
            "equity_currency": body.equity_currency,
            "mode": "paper",
            "execution_authorized": False,
        },
    )
    return {
        "ok": True,
        "session": _paper_session_payload(row),
        "execution_authorized": False,
    }


@router.get("/paper/positions")
def get_paper_positions(
    session_id: int,
    status_filter: str | None = None,
    limit: int = 50,
    offset: int = 0,
    sort_by: str = "updated_at",
    sort_direction: str = "desc",
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Return one tenant-scoped page plus complete counts for this paper session."""
    if status_filter not in (None, "open", "closed"):
        raise HTTPException(status_code=422, detail="invalid_position_status")
    if not 1 <= limit <= 200:
        raise HTTPException(status_code=422, detail="invalid_limit")
    if not 0 <= offset <= 1_000_000:
        raise HTTPException(status_code=422, detail="invalid_offset")
    if sort_by not in {"updated_at", "opened_at", "closed_at", "symbol", "side", "realized_pnl", "net_equity_pnl"}:
        raise HTTPException(status_code=422, detail="invalid_position_sort")
    if sort_direction not in {"asc", "desc"}:
        raise HTTPException(status_code=422, detail="invalid_position_sort_direction")
    owner_session = session.exec(
        _select(TradingBotPaperSession).where(
            TradingBotPaperSession.id == session_id,
            TradingBotPaperSession.user_id == user.id,
        )
    ).first()
    if owner_session is None:
        raise HTTPException(status_code=404, detail="paper_session_not_found")
    open_count = count_user_paper_positions(
        session, user_id=user.id, session_id=session_id, status="open",
    )
    closed_count = count_user_paper_positions(
        session, user_id=user.id, session_id=session_id, status="closed",
    )
    total_count = (
        open_count if status_filter == "open"
        else closed_count if status_filter == "closed"
        else open_count + closed_count
    )
    rows = list_user_paper_positions(
        session, user_id=user.id, session_id=session_id,
        status=status_filter, limit=limit, offset=offset,
        sort_by=sort_by, sort_direction=sort_direction,
    )
    position_ids = [row.id for row in rows if row.id is not None]
    fills_by_position: dict[int, list[TradingBotPaperFill]] = {}
    entry_modes: dict[int, str] = {}
    if position_ids:
        fill_rows = session.exec(
            _select(TradingBotPaperFill).where(
                TradingBotPaperFill.user_id == user.id,
                TradingBotPaperFill.session_id == session_id,
                TradingBotPaperFill.position_id.in_(position_ids),
            ).order_by(TradingBotPaperFill.created_at.asc(), TradingBotPaperFill.id.asc())
        ).all()
        for fill in fill_rows:
            fills_by_position.setdefault(fill.position_id, []).append(fill)
        entry_events = session.exec(
            _select(TradingBotPaperEvent).where(
                TradingBotPaperEvent.user_id == user.id,
                TradingBotPaperEvent.session_id == session_id,
                TradingBotPaperEvent.position_id.in_(position_ids),
                TradingBotPaperEvent.event_type == "paper_entry",
            ).order_by(TradingBotPaperEvent.created_at.asc(), TradingBotPaperEvent.id.asc())
        ).all()
        for event in entry_events:
            try:
                payload = json.loads(event.payload_json or "{}")
                mode = payload.get("entry_mode") if isinstance(payload, dict) else None
                if mode in {"manual", "automatic"}:
                    entry_modes.setdefault(event.position_id, mode)
            except (TypeError, ValueError, json.JSONDecodeError):
                continue
    try:
        session_config = json.loads(owner_session.config_json or "{}")
        if not isinstance(session_config, dict):
            session_config = {}
    except (TypeError, ValueError, json.JSONDecodeError):
        session_config = {}
    positions = []
    for row in rows:
        try:
            state = json.loads(row.state_json or "{}")
            if not isinstance(state, dict):
                state = {}
        except (TypeError, ValueError, json.JSONDecodeError):
            state = {}
        take_profits = state.get("take_profits")
        target_prices = (
            [str(item[0]) for item in take_profits if isinstance(item, (list, tuple)) and len(item) >= 1]
            if isinstance(take_profits, list) else []
        )
        take_profit_progress = []
        raw_filled_targets = state.get("take_profit_filled_quantities")
        if isinstance(take_profits, list):
            try:
                original_quantity_for_progress = Decimal(str(state.get("quantity", "0")))
                executed_targets_for_progress = {
                    int(value) for value in state.get("executed_take_profits", [])
                    if isinstance(value, int) and not isinstance(value, bool) and value >= 0
                }
                for target_index, target_item in enumerate(take_profits):
                    if not isinstance(target_item, (list, tuple)) or len(target_item) < 2:
                        continue
                    target_fraction = Decimal(str(target_item[1]))
                    filled_quantity = (
                        Decimal(str(raw_filled_targets[target_index]))
                        if isinstance(raw_filled_targets, list) and target_index < len(raw_filled_targets)
                        else Decimal("0")
                    )
                    target_quantity = original_quantity_for_progress * target_fraction
                    take_profit_progress.append({
                        "index": target_index + 1,
                        "filled_quantity": format(filled_quantity, "f"),
                        "target_quantity": format(target_quantity, "f"),
                        "status": (
                            "complete" if target_index in executed_targets_for_progress
                            else "partial" if filled_quantity > 0 else "pending"
                        ),
                    })
            except (ArithmeticError, TypeError, ValueError, InvalidOperation):
                take_profit_progress = []
        live_mark_price = None
        live_last_trade_price = None
        live_mark_source = None
        live_mark_at = None
        live_mark_timestamp_source = None
        live_mark_status = "unavailable"
        live_mark_age_seconds = None
        live_unrealized_pnl_estimate = None
        live_net_equity_pnl_estimate = None
        live_exit_fee_estimate = None
        live_exit_slippage_estimate = None
        if row.status == "open" and row.symbol.endswith("USDT") and row.side in {"long", "short"}:
            try:
                from core.nobitex_ws import get_nobitex_price_snapshot

                ticker = f"{row.symbol[:-4]}-USD"
                mark_snapshot = get_nobitex_price_snapshot(ticker)
                if isinstance(mark_snapshot, dict):
                    last_trade_price = None
                    try:
                        raw_last_trade = mark_snapshot.get("price")
                        if raw_last_trade is not None:
                            parsed_last_trade = Decimal(str(raw_last_trade))
                            if parsed_last_trade.is_finite() and parsed_last_trade > 0:
                                last_trade_price = parsed_last_trade
                    except (InvalidOperation, TypeError, ValueError):
                        last_trade_price = None
                    best_bid_raw = mark_snapshot.get("best_bid")
                    best_ask_raw = mark_snapshot.get("best_ask")
                    best_bid = best_ask = None
                    try:
                        best_bid = Decimal(str(best_bid_raw)) if best_bid_raw is not None else None
                        best_ask = Decimal(str(best_ask_raw)) if best_ask_raw is not None else None
                    except (InvalidOperation, TypeError, ValueError):
                        best_bid = best_ask = None
                    # Value an open long at the bid (the side it can sell into)
                    # and an open short at the ask (the side it must buy back at).
                    # A valid book is sufficient even when this publication omits
                    # lastTradePrice; last trade is only a fallback mark.
                    if (
                        best_bid is not None and best_ask is not None
                        and best_bid.is_finite() and best_ask.is_finite()
                        and best_bid > 0 and best_ask >= best_bid
                    ):
                        if row.side == "long":
                            mark = best_bid
                            mark_source = "best_bid"
                        else:
                            mark = best_ask
                            mark_source = "best_ask"
                    elif last_trade_price is not None:
                        mark = last_trade_price
                        mark_source = "last_trade_fallback"
                    else:
                        mark = None
                        mark_source = None
                    if mark_source in {"best_bid", "best_ask"}:
                        quote_observed_raw = mark_snapshot.get("book_observed_at") or mark_snapshot.get("observed_at")
                        quote_timestamp_source = mark_snapshot.get("book_timestamp_source") or mark_snapshot.get("timestamp_source")
                    else:
                        quote_observed_raw = mark_snapshot.get("price_observed_at") or mark_snapshot.get("observed_at")
                        quote_timestamp_source = mark_snapshot.get("price_timestamp_source") or mark_snapshot.get("timestamp_source")
                    observed_at = datetime.fromisoformat(str(quote_observed_raw).replace("Z", "+00:00"))
                    age_seconds = (datetime.now(timezone.utc) - observed_at.astimezone(timezone.utc)).total_seconds()
                    live_mark_age_seconds = round(age_seconds, 1)
                    if quote_timestamp_source != "exchange_last_update" or age_seconds < 0:
                        live_mark_status = "invalid"
                    elif age_seconds > 15:
                        live_mark_status = "stale"
                    elif mark is None:
                        live_mark_status = "unavailable"
                    entry = Decimal(str(state["entry_price"]))
                    remaining = Decimal(str(state["remaining_quantity"]))
                    entry_fee_remaining = Decimal(str(state.get("entry_fee_remaining", "0")))
                    costs = session_config.get("paper_execution_costs", {})
                    cost_snapshot = state.get("cost_profile_snapshot")
                    if isinstance(cost_snapshot, dict):
                        fee_rate = Decimal(str(cost_snapshot.get("fee_rate", costs.get("fee_rate", "0"))))
                        slippage_rate = Decimal(str(cost_snapshot.get("exit_slippage_rate", costs.get("exit_slippage_rate", "0"))))
                    else:
                        fee_rate = Decimal(str(costs.get("fee_rate", "0")))
                        slippage_rate = Decimal(str(costs.get("exit_slippage_rate", "0")))
                    if (
                        mark is not None and mark.is_finite() and mark > 0
                        and entry.is_finite() and entry > 0
                        and remaining.is_finite() and remaining >= 0
                        and entry_fee_remaining.is_finite() and entry_fee_remaining >= 0
                        and fee_rate.is_finite() and Decimal("0") <= fee_rate <= Decimal("0.1")
                        and slippage_rate.is_finite() and Decimal("0") <= slippage_rate <= Decimal("0.05")
                        and observed_at.tzinfo is not None and observed_at.utcoffset() is not None
                        and quote_timestamp_source == "exchange_last_update"
                        and 0 <= age_seconds <= 15
                    ):
                        gross = (mark - entry) * remaining if row.side == "long" else (entry - mark) * remaining
                        estimated_exit_price = mark * (
                            Decimal("1") - slippage_rate
                            if row.side == "long"
                            else Decimal("1") + slippage_rate
                        )
                        estimated_exit_fee = estimated_exit_price * remaining * fee_rate
                        estimated_exit_slippage = abs(estimated_exit_price - mark) * remaining
                        live_unrealized = gross - estimated_exit_fee - estimated_exit_slippage - entry_fee_remaining
                        live_net = Decimal(str(row.realized_pnl or "0")) + live_unrealized
                        live_mark_price = format(mark, "f")
                        live_mark_status = "fresh"
                        live_last_trade_price = None
                        if last_trade_price is not None:
                            try:
                                price_observed_raw = mark_snapshot.get("price_observed_at") or mark_snapshot.get("observed_at")
                                price_timestamp_source = mark_snapshot.get("price_timestamp_source") or mark_snapshot.get("timestamp_source")
                                price_observed_at = datetime.fromisoformat(str(price_observed_raw).replace("Z", "+00:00"))
                                price_age_seconds = (datetime.now(timezone.utc) - price_observed_at.astimezone(timezone.utc)).total_seconds()
                                if (
                                    price_timestamp_source == "exchange_last_update"
                                    and price_observed_at.tzinfo is not None
                                    and 0 <= price_age_seconds <= 15
                                ):
                                    live_last_trade_price = format(last_trade_price, "f")
                            except (TypeError, ValueError):
                                live_last_trade_price = None
                        live_mark_source = mark_source
                        live_mark_at = observed_at.astimezone(timezone.utc).isoformat()
                        live_mark_timestamp_source = quote_timestamp_source
                        live_unrealized_pnl_estimate = format(live_unrealized, "f")
                        live_net_equity_pnl_estimate = format(live_net, "f")
                        live_exit_fee_estimate = format(estimated_exit_fee, "f")
                        live_exit_slippage_estimate = format(estimated_exit_slippage, "f")
            except (ArithmeticError, KeyError, TypeError, ValueError, InvalidOperation):
                # Live marks are supplemental; persisted candle accounting remains authoritative.
                live_mark_status = "invalid"
        # Scenario estimates are independent of the live quote. They project the
        # net result if the remaining position were fully closed at each SL/TP
        # level, including already-realized PnL and snapshotted execution costs.
        level_estimates = []
        if row.status == "open" and row.side in {"long", "short"}:
            try:
                entry_for_levels = Decimal(str(state["entry_price"]))
                remaining_for_levels = Decimal(str(state["remaining_quantity"]))
                entry_fee_for_levels = Decimal(str(state.get("entry_fee_remaining", "0")))
                realized_for_levels = Decimal(str(row.realized_pnl or "0"))
                costs_for_levels = session_config.get("paper_execution_costs", {})
                snapshot_for_levels = state.get("cost_profile_snapshot")
                if isinstance(snapshot_for_levels, dict):
                    fee_for_levels = Decimal(str(snapshot_for_levels.get("fee_rate", costs_for_levels.get("fee_rate", "0"))))
                    slip_for_levels = Decimal(str(snapshot_for_levels.get("exit_slippage_rate", costs_for_levels.get("exit_slippage_rate", "0"))))
                else:
                    fee_for_levels = Decimal(str(costs_for_levels.get("fee_rate", "0")))
                    slip_for_levels = Decimal(str(costs_for_levels.get("exit_slippage_rate", "0")))
                leverage_for_levels = Decimal(str(state.get("leverage", "1")))
                initial_margin_for_levels = Decimal(str(state.get("initial_margin_usdt"))) if state.get("initial_margin_usdt") is not None else (
                    Decimal(str(state.get("quantity", "0"))) * entry_for_levels / leverage_for_levels
                    if leverage_for_levels > 0 else Decimal("0")
                )
                valid_projection = (
                    entry_for_levels.is_finite() and entry_for_levels > 0
                    and remaining_for_levels.is_finite() and remaining_for_levels > 0
                    and entry_fee_for_levels.is_finite() and entry_fee_for_levels >= 0
                    and realized_for_levels.is_finite()
                    and fee_for_levels.is_finite() and Decimal("0") <= fee_for_levels <= Decimal("0.1")
                    and slip_for_levels.is_finite() and Decimal("0") <= slip_for_levels <= Decimal("0.05")
                    and initial_margin_for_levels.is_finite() and initial_margin_for_levels > 0
                )
                if valid_projection:
                    def estimate_full_close(level_price: Decimal) -> dict:
                        adverse_exit = level_price * (
                            Decimal("1") - slip_for_levels
                            if row.side == "long"
                            else Decimal("1") + slip_for_levels
                        )
                        gross_at_level = (
                            (level_price - entry_for_levels) * remaining_for_levels
                            if row.side == "long"
                            else (entry_for_levels - level_price) * remaining_for_levels
                        )
                        exit_fee_at_level = adverse_exit * remaining_for_levels * fee_for_levels
                        exit_slippage_at_level = abs(adverse_exit - level_price) * remaining_for_levels
                        net_at_level = (
                            realized_for_levels + gross_at_level - exit_fee_at_level
                            - exit_slippage_at_level - entry_fee_for_levels
                        )
                        return {
                            "net_pnl": format(net_at_level, "f"),
                            "pnl_pct": format(net_at_level / initial_margin_for_levels * Decimal("100"), "f"),
                            "exit_fee": format(exit_fee_at_level, "f"),
                            "exit_slippage": format(exit_slippage_at_level, "f"),
                        }

                    stop_for_levels = state.get("stop_loss")
                    if stop_for_levels is not None:
                        stop_price = Decimal(str(stop_for_levels))
                        if stop_price.is_finite() and stop_price > 0:
                            level_estimates.append({
                                "kind": "stop_loss", "index": None,
                                "price": format(stop_price, "f"),
                                **estimate_full_close(stop_price),
                            })
                    raw_targets_for_levels = state.get("take_profits")
                    executed_for_levels = state.get("executed_take_profits", [])
                    executed_set = {
                        int(value) for value in executed_for_levels
                        if isinstance(value, int) and not isinstance(value, bool) and value >= 0
                    } if isinstance(executed_for_levels, list) else set()
                    if isinstance(raw_targets_for_levels, list):
                        for target_index, target_item in enumerate(raw_targets_for_levels):
                            if target_index in executed_set or not isinstance(target_item, (list, tuple)) or not target_item:
                                continue
                            target_price = Decimal(str(target_item[0]))
                            if target_price.is_finite() and target_price > 0:
                                level_estimates.append({
                                    "kind": "take_profit", "index": target_index + 1,
                                    "price": format(target_price, "f"),
                                    **estimate_full_close(target_price),
                                })
            except (ArithmeticError, KeyError, TypeError, ValueError, InvalidOperation):
                # Missing or malformed cost/position metadata must not produce
                # plausible-looking scenario numbers.
                level_estimates = []
        position_fills = fills_by_position.get(row.id, [])
        closed_quantity = Decimal("0")
        exit_notional = Decimal("0")
        entry_quantity = Decimal("0")
        entry_notional = Decimal("0")
        entry_fee = Decimal("0")
        simulated_fill_fees = Decimal("0")
        total_simulated_fill_slippage = Decimal("0")
        fill_data_complete = True
        for fill in position_fills:
            try:
                fill_price = Decimal(str(fill.price))
                fill_quantity = Decimal(str(fill.quantity))
                fill_fee = Decimal(str(fill.fee))
                fill_slippage = Decimal(str(fill.slippage))
                if (
                    not all(value.is_finite() for value in (fill_price, fill_quantity, fill_fee, fill_slippage))
                    or fill_price <= 0 or fill_quantity <= 0 or fill_fee < 0 or fill_slippage < 0
                ):
                    fill_data_complete = False
                    continue
                simulated_fill_fees += fill_fee
                total_simulated_fill_slippage += fill_slippage
                if fill.reason == "entry":
                    entry_quantity += fill_quantity
                    entry_notional += fill_price * fill_quantity
                    entry_fee += fill_fee
                elif fill.reason in {"manual_close", "expired", "stop_loss", "take_profit"}:
                    closed_quantity += fill_quantity
                    exit_notional += fill_price * fill_quantity
                else:
                    # Unknown fill reasons must never be silently interpreted as exits.
                    fill_data_complete = False
            except (InvalidOperation, TypeError, ValueError):
                fill_data_complete = False
                continue
        average_entry_fill_price = entry_notional / entry_quantity if entry_quantity > 0 else None
        average_exit_price = exit_notional / closed_quantity if closed_quantity > 0 else None
        direction = Decimal("1") if row.side == "long" else Decimal("-1")
        # Fill prices already contain simulated adverse slippage. Never subtract
        # fill.slippage again from PnL; doing so would double-count execution impact.
        # Reconcile only fully closed positions. An open position has not
        # realized its entry fee and exit PnL as one completed round trip yet.
        try:
            expected_quantity = Decimal(str(state.get("quantity")))
            remaining_quantity_state = Decimal(str(state.get("remaining_quantity")))
            state_quantity_complete = (
                expected_quantity.is_finite()
                and expected_quantity > 0
                and remaining_quantity_state.is_finite()
                and remaining_quantity_state == 0
                and abs(entry_quantity - expected_quantity) <= Decimal("0.00000001")
            )
        except (InvalidOperation, TypeError, ValueError):
            state_quantity_complete = False
        fills_cover_closed_position = (
            row.status == "closed"
            and row.side in {"long", "short"}
            and fill_data_complete
            and state_quantity_complete
            and entry_quantity > 0
            and closed_quantity > 0
            and abs(entry_quantity - closed_quantity) <= Decimal("0.00000001")
        )
        gross_pnl_from_fills = (
            sum(
                (
                    (Decimal(str(fill.price)) - average_entry_fill_price)
                    * Decimal(str(fill.quantity)) * direction
                    for fill in position_fills
                    if fill.reason in {"manual_close", "expired", "stop_loss", "take_profit"}
                ),
                Decimal("0"),
            )
            if average_entry_fill_price is not None
            and fill_data_complete
            and fills_cover_closed_position else None
        )
        recomputed_net_pnl = (
            gross_pnl_from_fills - simulated_fill_fees
            if gross_pnl_from_fills is not None and fill_data_complete else None
        )
        try:
            # The engine's realized_pnl includes any modeled renewal charges.
            # Fill reconstruction intentionally excludes renewal charges, so
            # normalize the stored value to the same accounting scope first.
            stored_realized = Decimal(str(row.realized_pnl))
            renewal_fees_stored = Decimal(str(state.get("renewal_fees", "0")))
            if (
                not stored_realized.is_finite()
                or not renewal_fees_stored.is_finite()
                or renewal_fees_stored < 0
            ):
                raise InvalidOperation
            stored_realized_excluding_renewal = stored_realized + renewal_fees_stored
        except (InvalidOperation, TypeError, ValueError):
            stored_realized_excluding_renewal = None
        reconciliation_delta = (
            recomputed_net_pnl - stored_realized_excluding_renewal
            if recomputed_net_pnl is not None
            and stored_realized_excluding_renewal is not None
            and stored_realized_excluding_renewal.is_finite()
            else None
        )
        reconciliation_status = (
            "not_applicable_open" if row.status != "closed"
            else "insufficient_fill_data" if reconciliation_delta is None
            else "matched" if abs(reconciliation_delta) <= Decimal("0.00000001")
            else "mismatch"
        )
        exit_reasons = [
            fill.reason for fill in position_fills
            if fill.reason in {"manual_close", "expired", "stop_loss", "take_profit"}
        ]
        close_reason = exit_reasons[-1] if row.status == "closed" and exit_reasons else None
        opened_at_utc = row.opened_at
        closed_at_utc = row.closed_at or datetime.now(timezone.utc)
        if opened_at_utc is not None and opened_at_utc.tzinfo is None:
            opened_at_utc = opened_at_utc.replace(tzinfo=timezone.utc)
        if closed_at_utc.tzinfo is None:
            closed_at_utc = closed_at_utc.replace(tzinfo=timezone.utc)
        duration_seconds = max(0, int((closed_at_utc - opened_at_utc).total_seconds())) if opened_at_utc else None
        duration_hours = (Decimal(duration_seconds) / Decimal("3600")) if duration_seconds is not None else None
        renewal_periods_elapsed = int(duration_seconds // (8 * 3600)) if duration_seconds is not None else None
        try:
            entry_reference = Decimal(str(state.get("entry_price")))
            initial_quantity = Decimal(str(state.get("quantity")))
            remaining_quantity_for_notional = Decimal(str(state.get("remaining_quantity")))
            current_exit_reference = (
                Decimal(str(live_mark_price)) if live_mark_price is not None
                else entry_reference
            )
            if any(not value.is_finite() or value < 0 for value in (
                entry_reference, initial_quantity,
                remaining_quantity_for_notional, current_exit_reference,
            )):
                raise InvalidOperation
            initial_notional_usdt = entry_reference * initial_quantity
            remaining_notional_usdt = current_exit_reference * remaining_quantity_for_notional
        except (InvalidOperation, TypeError, ValueError):
            initial_notional_usdt = None
            remaining_notional_usdt = None
        positions.append({
            "id": row.id,
            "symbol": row.symbol,
            "timeframe": row.timeframe,
            "side": row.side,
            "status": row.status,
            "realized_pnl": row.realized_pnl,
            "unrealized_pnl": row.unrealized_pnl,
            "net_equity_pnl": row.net_equity_pnl,
            "unrealized_exit_fee_estimate": live_exit_fee_estimate or (str(state.get("last_unrealized_exit_fee")) if state.get("last_unrealized_exit_fee") is not None else None),
            "unrealized_exit_slippage_estimate": live_exit_slippage_estimate or (str(state.get("last_unrealized_exit_slippage")) if state.get("last_unrealized_exit_slippage") is not None else None),
            "paper_fee_rate": str((state.get("cost_profile_snapshot") or {}).get("fee_rate")) if isinstance(state.get("cost_profile_snapshot"), dict) and (state.get("cost_profile_snapshot") or {}).get("fee_rate") is not None else (str((session_config.get("paper_execution_costs") or {}).get("fee_rate")) if isinstance(session_config.get("paper_execution_costs"), dict) and (session_config.get("paper_execution_costs") or {}).get("fee_rate") is not None else None),
            "paper_exit_slippage_rate": str((state.get("cost_profile_snapshot") or {}).get("exit_slippage_rate")) if isinstance(state.get("cost_profile_snapshot"), dict) and (state.get("cost_profile_snapshot") or {}).get("exit_slippage_rate") is not None else (str((session_config.get("paper_execution_costs") or {}).get("exit_slippage_rate")) if isinstance(session_config.get("paper_execution_costs"), dict) and (session_config.get("paper_execution_costs") or {}).get("exit_slippage_rate") is not None else None),
            "cost_profile_source": (state.get("cost_profile_snapshot") or {}).get("source") if isinstance(state.get("cost_profile_snapshot"), dict) else "legacy_session_settings_unavailable",
            "opened_at": row.opened_at.isoformat() if row.opened_at else None,
            "closed_at": row.closed_at.isoformat() if row.closed_at else None,
            "duration_seconds": duration_seconds,
            "duration_hours": format(duration_hours, ".2f") if duration_hours is not None else None,
            "renewal_periods_elapsed": renewal_periods_elapsed,
            "renewal_fee_model_supported": False,
            "renewal_fee_included": False,
            "net_pnl_scope": "simulated_fills_excluding_renewal",
            "entry_price": str(state.get("entry_price")) if state.get("entry_price") is not None else None,
            "exit_price": format(average_exit_price, "f") if average_exit_price is not None else None,
            "closed_quantity": format(closed_quantity, "f"),
            "entry_fee_simulated": format(entry_fee, "f"),
            "fill_fees_simulated": format(simulated_fill_fees, "f"),
            "fill_slippage_simulated": format(total_simulated_fill_slippage, "f"),
            "gross_pnl_recomputed_from_fills": format(gross_pnl_from_fills, "f") if gross_pnl_from_fills is not None else None,
            "net_pnl_recomputed_from_fills_excluding_renewal": format(recomputed_net_pnl, "f") if recomputed_net_pnl is not None else None,
            "stored_realized_pnl_excluding_renewal": format(stored_realized_excluding_renewal, "f") if stored_realized_excluding_renewal is not None else None,
            "reconciliation_delta_vs_stored_realized_pnl": format(reconciliation_delta, "f") if reconciliation_delta is not None else None,
            "reconciliation_status": reconciliation_status,
            "fill_data_complete": fill_data_complete,
            # Backward-compatible aliases; values are simulated, never exchange-verified.
            "entry_fee_verified": format(entry_fee, "f"),
            "fill_fees_verified": format(simulated_fill_fees, "f"),
            "fill_count": len(position_fills),
            "entry_mode": entry_modes.get(row.id),
            "close_reason": close_reason,
            "stop_loss": str(state.get("stop_loss")) if state.get("stop_loss") is not None else None,
            "quantity": str(state.get("quantity")) if state.get("quantity") is not None else None,
            "remaining_quantity": str(state.get("remaining_quantity")) if state.get("remaining_quantity") is not None else None,
            "margin_usdt": str(state.get("margin_usdt")) if state.get("margin_usdt") is not None else None,
            "initial_notional_usdt": format(initial_notional_usdt, "f") if initial_notional_usdt is not None else None,
            "remaining_notional_usdt": format(remaining_notional_usdt, "f") if remaining_notional_usdt is not None else None,
            "initial_margin_usdt": str(
                state.get("initial_margin_usdt")
                if state.get("initial_margin_usdt") is not None
                else (
                    Decimal(str(state.get("margin_usdt", "0")))
                    * Decimal(str(state.get("quantity", "0")))
                    / Decimal(str(state.get("remaining_quantity", "0")))
                    if Decimal(str(state.get("remaining_quantity", "0"))) > 0
                    else (
                        Decimal(str(state.get("quantity", "0")))
                        * Decimal(str(state.get("entry_price", "0")))
                        / Decimal(str(state.get("leverage", "1")))
                        if Decimal(str(state.get("leverage", "1"))) > 0 else Decimal("0")
                    )
                )
            ),
            "leverage": str(state.get("leverage")) if state.get("leverage") is not None else None,
            "take_profits": target_prices,
            "take_profit_progress": take_profit_progress,
            "breakeven_activated": state.get("breakeven_activated") is True,
            "live_mark_price": live_mark_price,
            "live_last_trade_price": live_last_trade_price,
            "live_mark_source": live_mark_source,
            "live_mark_at": live_mark_at,
            "live_mark_timestamp_source": live_mark_timestamp_source,
            "live_mark_status": live_mark_status,
            "live_mark_age_seconds": live_mark_age_seconds,
            "live_exit_fee_estimate": live_exit_fee_estimate,
            "live_exit_slippage_estimate": live_exit_slippage_estimate,
            "live_unrealized_pnl_estimate": live_unrealized_pnl_estimate,
            "live_net_equity_pnl_estimate": live_net_equity_pnl_estimate,
            "level_estimates": level_estimates,
            "execution_authorized": False,
        })
    return {
        "ok": True,
        "session_id": session_id,
        "positions": positions,
        "pagination": {
            "limit": limit,
            "offset": offset,
            "total": total_count,
            "has_more": offset + len(positions) < total_count,
        },
        "counts": {"open": open_count, "closed": closed_count, "total": open_count + closed_count},
        "execution_authorized": False,
    }


@router.get("/paper/positions/export")
def export_paper_positions_excel(
    session_id: int,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Export a bounded, tenant-scoped closed-position history as an Excel workbook."""
    rate_limit_user(request, "trading_bot_paper_export_user", user.id, limit=3, window_sec=60)
    first_page = get_paper_positions(
        session_id=session_id,
        status_filter="closed",
        limit=200,
        offset=0,
        user=user,
        session=session,
    )
    total = int(first_page.get("pagination", {}).get("total") or 0)
    export_limit = 10_000
    rows = list(first_page.get("positions") or [])
    for offset in range(200, min(total, export_limit), 200):
        page = get_paper_positions(
            session_id=session_id,
            status_filter="closed",
            limit=200,
            offset=offset,
            user=user,
            session=session,
        )
        rows.extend(page.get("positions") or [])
    truncated = total > export_limit

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Closed trades"
    headers = [
        "شماره معامله", "نماد", "تایم‌فریم", "تاریخ ورود", "تاریخ خروج", "جهت",
        "قیمت ورود", "میانگین قیمت خروج", "اهرم", "مارجین اولیه (USDT)", "مارجین باقی‌مانده (USDT)",
        "سود/زیان شبیه‌سازی‌شده بدون تمدید (USDT)", "بازده نسبت به مارجین اولیه (%)",
        "حجم اولیه", "حجم بسته‌شده", "حجم باقی‌مانده",
        "کارمزد Fill شبیه‌سازی‌شده (USDT)", "لغزش شبیه‌سازی‌شده ثبت‌شده (USDT)",
        "کارمزد هر سمت فرض‌شده (%)", "لغزش خروج فرض‌شده (%)", "حد ضرر", "اهداف سود",
        "دلیل بسته‌شدن", "نوع ورود", "تعداد Fill",
        "مدت معامله (ساعت)", "پنجره‌های ۸ساعته سپری‌شده؛ بدون هزینه تمدید",
        "سود ناخالص بازسازی‌شده از Fillها (USDT)", "سود خالص بازسازی‌شده بدون تمدید (USDT)",
        "سود ثبت‌شده هم‌مبنا بدون تمدید (USDT)", "اختلاف تطبیق (USDT)", "وضعیت تطبیق Fillها",
    ]
    sheet.append(headers)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="173047")
        cell.alignment = Alignment(horizontal="center", vertical="center")
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:AF{max(1, len(rows) + 1)}"
    for item in rows:
        pnl = None
        pnl_pct = None
        try:
            margin = Decimal(str(item.get("initial_margin_usdt") or item.get("margin_usdt") or "0"))
            pnl_value = (
                item.get("net_pnl_recomputed_from_fills_excluding_renewal")
                if item.get("reconciliation_status") == "matched"
                else None
            )
            pnl = Decimal(str(pnl_value)) if pnl_value is not None else None
            pnl_pct = (pnl / margin * Decimal("100")) if pnl is not None and margin > 0 else None
        except (InvalidOperation, TypeError, ValueError, ArithmeticError):
            pnl_pct = None
        def numeric(value):
            try:
                parsed = Decimal(str(value))
                return float(parsed) if parsed.is_finite() else None
            except (InvalidOperation, TypeError, ValueError):
                return None
        sheet.append([
            item.get("id"),
            item.get("symbol"),
            item.get("timeframe"),
            item.get("opened_at"),
            item.get("closed_at"),
            "خرید" if item.get("side") == "long" else "فروش",
            numeric(item.get("entry_price")),
            numeric(item.get("exit_price")),
            numeric(item.get("leverage")),
            numeric(item.get("initial_margin_usdt") or item.get("margin_usdt")),
            numeric(item.get("margin_usdt")),
            float(pnl) if pnl is not None and pnl.is_finite() else None,
            float(pnl_pct) if pnl_pct is not None and pnl_pct.is_finite() else None,
            numeric(item.get("quantity")),
            numeric(item.get("closed_quantity")),
            numeric(item.get("remaining_quantity")),
            numeric(item.get("fill_fees_simulated")),
            numeric(item.get("fill_slippage_simulated")),
            (numeric(item.get("paper_fee_rate")) * 100) if numeric(item.get("paper_fee_rate")) is not None else None,
            (numeric(item.get("paper_exit_slippage_rate")) * 100) if numeric(item.get("paper_exit_slippage_rate")) is not None else None,
            numeric(item.get("stop_loss")),
            " / ".join(str(value) for value in (item.get("take_profits") or [])),
            {"take_profit": "حد سود (TP)", "stop_loss": "حد ضرر (SL)", "manual_close": "بستن دستی", "expired": "پایان مهلت"}.get(item.get("close_reason"), "نامشخص"),
            "خودکار" if item.get("entry_mode") == "automatic" else (
                "نیمه‌خودکار" if item.get("entry_mode") == "manual" else "نامشخص"
            ),
            int(item.get("fill_count") or 0),
            numeric(item.get("duration_hours")),
            int(item.get("renewal_periods_elapsed") or 0),
            numeric(item.get("gross_pnl_recomputed_from_fills")),
            numeric(item.get("net_pnl_recomputed_from_fills_excluding_renewal")),
            numeric(item.get("stored_realized_pnl_excluding_renewal")),
            numeric(item.get("reconciliation_delta_vs_stored_realized_pnl")),
            {"matched": "تطبیق‌شده", "mismatch": "مغایرت", "insufficient_fill_data": "داده ناکافی", "not_applicable_open": "موقعیت باز"}.get(item.get("reconciliation_status"), "نامشخص"),
        ])
    if truncated:
        sheet.append([])
        sheet.append([f"توجه: از {total} سابقه بسته‌شده، فقط {export_limit} مورد اخیر صادر شده است."])
    widths = [12, 16, 12, 24, 24, 12, 18, 18, 10, 16, 16, 22, 22, 16, 16, 16, 24, 24, 18, 18, 18, 30, 18, 16, 12, 16, 18, 22, 24, 24, 20, 20]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(horizontal="center", vertical="center")
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return Response(
        content=output.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="trademun-paper-closed-trades.xlsx"'},
    )


@router.get("/paper/events")
def get_paper_event_history(
    session_id: int,
    request: Request,
    limit: int = 50,
    before_id: int | None = None,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Return a bounded, tenant-scoped, newest-first audit timeline for a paper session."""
    rate_limit_user(request, "trading_bot_paper_events_user", user.id, limit=30, window_sec=60)
    if not 1 <= limit <= 100:
        raise HTTPException(status_code=422, detail="invalid_limit")
    if before_id is not None and before_id <= 0:
        raise HTTPException(status_code=422, detail="invalid_before_id")

    owner_session = session.exec(
        _select(TradingBotPaperSession).where(
            TradingBotPaperSession.id == session_id,
            TradingBotPaperSession.user_id == user.id,
        )
    ).first()
    if owner_session is None:
        raise HTTPException(status_code=404, detail="paper_session_not_found")

    query = _select(TradingBotPaperEvent).where(
        TradingBotPaperEvent.user_id == user.id,
        TradingBotPaperEvent.session_id == session_id,
    )
    if before_id is not None:
        query = query.where(TradingBotPaperEvent.id < before_id)
    rows = session.exec(
        query.order_by(
            TradingBotPaperEvent.id.desc(),
        ).limit(limit + 1)
    ).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    events = []
    for row in rows:
        try:
            payload = json.loads(row.payload_json or "{}")
            if not isinstance(payload, dict):
                payload = {}
        except (TypeError, ValueError, json.JSONDecodeError):
            payload = {"payload_unavailable": True}
        events.append({
            "id": row.id,
            "position_id": row.position_id,
            "event_type": row.event_type,
            "payload": payload,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        })
    return {
        "ok": True,
        "session_id": session_id,
        "events": events,
        "has_more": has_more,
        "next_before_id": rows[-1].id if has_more and rows else None,
        "execution_authorized": False,
    }


@router.get("/paper/cost-events")
def get_paper_cost_ledger(
    session_id: int,
    request: Request,
    limit: int = 50,
    before_id: int | None = None,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Return tenant-scoped immutable cost evidence; no PnL posting occurs here."""
    rate_limit_user(request, "trading_bot_paper_cost_events_user", user.id, limit=30, window_sec=60)
    if not 1 <= limit <= 100:
        raise HTTPException(status_code=422, detail="invalid_limit")
    if before_id is not None and before_id <= 0:
        raise HTTPException(status_code=422, detail="invalid_before_id")

    owner_session = session.exec(
        _select(TradingBotPaperSession).where(
            TradingBotPaperSession.id == session_id,
            TradingBotPaperSession.user_id == user.id,
        )
    ).first()
    if owner_session is None:
        raise HTTPException(status_code=404, detail="paper_session_not_found")

    rows = list_user_paper_cost_events(
        session, user_id=user.id, session_id=session_id,
        limit=limit + 1, before_id=before_id,
    )
    has_more = len(rows) > limit
    rows = rows[:limit]
    events = []
    for row in rows:
        try:
            evidence = json.loads(row.evidence_json or "{}")
            if not isinstance(evidence, dict):
                evidence = {}
        except (TypeError, ValueError, json.JSONDecodeError):
            evidence = {"evidence_unavailable": True}
        events.append({
            "id": row.id,
            "position_id": row.position_id,
            "event_kind": row.event_kind,
            "cost_type": row.cost_type,
            "amount": row.amount,
            "currency": row.currency,
            "source": row.source,
            "verification_reference": row.verification_reference,
            "occurred_at": row.occurred_at.isoformat() if row.occurred_at else None,
            "observed_at": row.observed_at.isoformat() if row.observed_at else None,
            "evidence": evidence,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        })

    # Summary flags must cover the entire session, not only the bounded
    # page returned to the UI. Otherwise an older verified charge can disappear
    # from the first page and incorrectly clear the reconciliation warning.
    snapshots = session.exec(
        _select(func.count(TradingBotPaperCostEvent.id)).where(
            TradingBotPaperCostEvent.user_id == user.id,
            TradingBotPaperCostEvent.session_id == session_id,
            TradingBotPaperCostEvent.event_kind == "evidence_snapshot",
        )
    ).one()
    charges = session.exec(
        _select(func.count(TradingBotPaperCostEvent.id)).where(
            TradingBotPaperCostEvent.user_id == user.id,
            TradingBotPaperCostEvent.session_id == session_id,
            TradingBotPaperCostEvent.event_kind == "verified_charge",
        )
    ).one()
    return {
        "ok": True,
        "session_id": session_id,
        "events": events,
        "has_more": has_more,
        "next_before_id": rows[-1].id if has_more and rows else None,
        "summary": {
            "returned_count": len(events),
            "total_count": snapshots + charges,
            "snapshot_count": snapshots,
            "charge_count": charges,
            "has_verified_charge_records": charges > 0,
            "reconciliation_required": charges > 0,
        },
        "pnl_posting_enabled": False,
        "execution_authorized": False,
    }


@router.post("/paper/session/{session_id}/stop")
def stop_user_paper_session(
    session_id: int,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    rate_limit_for(request, "trading_bot_paper_stop_ip", limit=10, window_sec=3600)
    rate_limit_user(request, "trading_bot_paper_stop_user", user.id, limit=5, window_sec=3600)
    try:
        row = stop_paper_session(session, user_id=user.id, session_id=session_id)
    except PaperPersistenceError as exc:
        code = str(exc)
        if code == "paper_session_not_found":
            raise HTTPException(status_code=404, detail=code) from None
        if code == "paper_session_has_open_positions":
            raise HTTPException(status_code=409, detail=code) from None
        raise HTTPException(status_code=422, detail=code) from None
    _record_paper_api_event(
        session,
        user_id=user.id,
        session_id=row.id,
        event_type="paper_session_stopped",
        payload={"status": row.status, "execution_authorized": False},
    )
    return {
        "ok": True,
        "session": _paper_session_payload(row),
        "execution_authorized": False,
    }


@router.get("/paper/market-universe")
def get_paper_market_universe(
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Return only active public Nobitex USDT margin markets supported by Trademun OHLCV."""
    rate_limit_for(request, "trading_bot_market_universe_ip", limit=20, window_sec=3600)
    rate_limit_user(request, "trading_bot_market_universe_user", user.id, limit=10, window_sec=3600)
    try:
        catalog = _margin_market_catalog_for_user(session, user.id)
        markets = available_nobitex_margin_symbols(catalog)
    except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
        _raise_credential_error(exc)
    except (NobitexMarketDataError, OpportunityPreferencesError):
        raise HTTPException(status_code=503, detail="nobitex_market_universe_unavailable") from None
    return {
        "ok": True,
        "provider": "nobitex",
        "quote_currency": "USDT",
        "markets": markets,
        "default_symbols": list(DEFAULT_SYMBOLS),
        "unavailable_default_symbols": [symbol for symbol in DEFAULT_SYMBOLS if symbol not in {row["symbol"] for row in markets}],
        "maximum_custom_symbols": MAX_CUSTOM_SYMBOLS,
        "maximum_selected_symbols": MAX_SELECTED_SYMBOLS,
        "execution_authorized": False,
    }


@router.get("/paper/opportunity-preferences")
def get_paper_opportunity_preferences(
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    rate_limit_user(request, "trading_bot_opportunity_preferences_user", user.id, limit=20, window_sec=60)
    row = session.exec(
        _select(TradingBotPaperSession).where(
            TradingBotPaperSession.user_id == user.id,
            TradingBotPaperSession.status == "active",
        ).limit(1)
    ).first()
    if row is None:
        raise HTTPException(status_code=409, detail="active_paper_session_required")
    try:
        markets = available_nobitex_margin_symbols(_margin_market_catalog_for_user(session, user.id))
        config = json.loads(row.config_json or "{}")
        saved = config.get("opportunity_preferences") if isinstance(config, dict) else None
        if isinstance(saved, dict):
            # Upgrade only the untouched six-symbol default watchlist. Preserve
            # any custom user selection while adding Tether Gold to defaults.
            legacy_default_symbols = [
                "BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "BNBUSDT", "DOGEUSDT"
            ]
            available_symbols = {item["symbol"] for item in markets}
            if saved.get("symbols") == legacy_default_symbols and "XAUTUSDT" in available_symbols:
                saved = {**saved, "symbols": [*legacy_default_symbols, "XAUTUSDT"]}
            legacy_default_timeframes = ["۳۰ دقیقه", "۱ ساعت", "روزانه"]
            if saved.get("timeframes") == legacy_default_timeframes:
                saved = {**saved, "timeframes": list(DEFAULT_TIMEFRAMES)}
        preferences = (
            validate_opportunity_preferences(saved, available_symbols=markets, allow_legacy=True)
            if isinstance(saved, dict)
            else default_opportunity_preferences(markets)
        )
        if not isinstance(config, dict):
            config = {}
        if config.get("opportunity_preferences") != preferences:
            config["opportunity_preferences"] = preferences
            row.config_json = json.dumps(config, separators=(",", ":"), sort_keys=True)
            session.add(row)
            session.commit()
    except OpportunityPreferencesError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except (NobitexMarketDataError, ValueError, TypeError, json.JSONDecodeError):
        raise HTTPException(status_code=503, detail="nobitex_market_universe_unavailable") from None
    return {
        "ok": True,
        "session_id": row.id,
        "available_markets": markets,
        "default_symbols": list(DEFAULT_SYMBOLS),
        "unavailable_default_symbols": [symbol for symbol in DEFAULT_SYMBOLS if symbol not in {row["symbol"] for row in markets}],
        "maximum_custom_symbols": MAX_CUSTOM_SYMBOLS,
        "maximum_selected_symbols": MAX_SELECTED_SYMBOLS,
        "preferences": preferences,
        "background_scan_enabled": config.get("opportunity_background_scan_enabled") is True,
        "background_scan_worker_enabled": settings.TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED,
        "background_scan_last_scan_at": config.get("opportunity_background_last_scan_at"),
        "background_scan_last_scan_status": config.get("opportunity_background_last_scan_status"),
        "automation_enabled": False,
        "execution_authorized": False,
    }


@router.put("/paper/opportunity-preferences")
def update_paper_opportunity_preferences(
    body: PaperOpportunityPreferencesRequest,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    rate_limit_for(request, "trading_bot_opportunity_preferences_write_ip", limit=10, window_sec=3600)
    rate_limit_user(request, "trading_bot_opportunity_preferences_write_user", user.id, limit=5, window_sec=3600)
    row = session.exec(
        _select(TradingBotPaperSession).where(
            TradingBotPaperSession.user_id == user.id,
            TradingBotPaperSession.status == "active",
        ).with_for_update().limit(1)
    ).first()
    if row is None:
        raise HTTPException(status_code=409, detail="active_paper_session_required")
    try:
        markets = available_nobitex_margin_symbols(_margin_market_catalog_for_user(session, user.id))
        preferences = validate_opportunity_preferences(body.model_dump(), available_symbols=markets)
        config = json.loads(row.config_json or "{}")
        if not isinstance(config, dict):
            raise ValueError("invalid_config")
        config["opportunity_preferences"] = preferences
        config["mode"] = "paper"
        config["execution_authorized"] = False
        row.config_json = json.dumps(config, separators=(",", ":"), sort_keys=True)
        row.updated_at = datetime.now(timezone.utc)
        session.add(row)
        session.commit()
        session.refresh(row)
    except OpportunityPreferencesError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except NobitexMarketDataError:
        session.rollback()
        raise HTTPException(status_code=503, detail="nobitex_market_universe_unavailable") from None
    except (ValueError, TypeError, json.JSONDecodeError):
        session.rollback()
        raise HTTPException(status_code=422, detail="invalid_opportunity_preferences") from None
    _record_paper_api_event(
        session,
        user_id=user.id,
        session_id=row.id,
        event_type="opportunity_preferences_updated",
        payload={"preferences": preferences, "execution_authorized": False},
    )
    return {
        "ok": True,
        "session_id": row.id,
        "preferences": preferences,
        "background_scan_enabled": config.get("opportunity_background_scan_enabled") is True,
        "background_scan_worker_enabled": settings.TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED,
        "background_scan_last_scan_at": config.get("opportunity_background_last_scan_at"),
        "background_scan_last_scan_status": config.get("opportunity_background_last_scan_status"),
        "automation_enabled": False,
        "execution_authorized": False,
    }


@router.put("/paper/opportunity-background-scan")
def set_paper_opportunity_background_scan(
    body: PaperOpportunityScanRequest,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Enable or disable observation-only scheduled scans for the user's active paper session."""
    rate_limit_for(request, "trading_bot_background_scan_write_ip", limit=10, window_sec=3600)
    rate_limit_user(request, "trading_bot_background_scan_write_user", user.id, limit=5, window_sec=3600)
    row = session.exec(
        _select(TradingBotPaperSession).where(
            TradingBotPaperSession.user_id == user.id,
            TradingBotPaperSession.status == "active",
        ).with_for_update().limit(1)
    ).first()
    if row is None:
        raise HTTPException(status_code=409, detail="active_paper_session_required")
    try:
        config = json.loads(row.config_json or "{}")
        if not isinstance(config, dict):
            raise ValueError("invalid_config")
        if config.get("mode") != "paper" or config.get("execution_authorized") is not False:
            raise ValueError("paper_session_mode_not_safe")
        config["opportunity_background_scan_enabled"] = body.active
        if not body.active:
            config["opportunity_background_scan_disabled_at"] = datetime.now(timezone.utc).isoformat()
        else:
            config.pop("opportunity_background_scan_disabled_at", None)
        row.config_json = json.dumps(config, separators=(",", ":"), sort_keys=True)
        row.updated_at = datetime.now(timezone.utc)
        session.add(row)
        session.commit()
        session.refresh(row)
    except (ValueError, TypeError, json.JSONDecodeError):
        session.rollback()
        raise HTTPException(status_code=409, detail="paper_session_config_invalid") from None
    _record_paper_api_event(
        session,
        user_id=user.id,
        session_id=row.id,
        event_type="opportunity_scan_toggled",
        payload={
            "active": body.active,
            "scan_only": True,
            "positions_created": 0,
            "exchange_orders_submitted": 0,
            "execution_authorized": False,
        },
    )
    return {
        "ok": True,
        "session_id": row.id,
        "background_scan_enabled": body.active,
        "background_scan_worker_enabled": settings.TRADING_BOT_OPPORTUNITY_SCAN_WORKER_ENABLED,
        "background_scan_last_scan_at": config.get("opportunity_background_last_scan_at"),
        "background_scan_last_scan_status": config.get("opportunity_background_last_scan_status"),
        "scan_interval_minutes": 10,
        "maximum_sessions_per_cycle": 5,
        "maximum_analysis_attempts_per_session": 40,
        "paper_auto_entry_enabled": False,
        "execution_authorized": False,
    }


@router.get("/paper/historical-benchmark")
def get_historical_signal_benchmark(
    request: Request,
    response: Response,
    _admin=Depends(require_admin),
    session: Session = Depends(get_session),
):
    """Expose aggregate-only verified signal statistics to authenticated admins only."""
    rate_limit_for(
        request,
        "trading_bot_historical_benchmark_ip",
        limit=30,
        window_sec=3600,
    )
    from services.trading_bot_signal_analytics import load_recent_verified_signal_report

    report = load_recent_verified_signal_report(
        session,
        sample_size=500,
        min_group_samples=20,
    )
    response.headers["Cache-Control"] = "private, max-age=300"
    response.headers["X-Benchmark-Scope"] = "aggregate-only"
    return {
        "ok": True,
        "report": report,
        "aggregate_only": True,
        "execution_authorized": False,
    }


@router.get("/paper/opportunities")
def get_paper_opportunities(
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Analyze a bounded Nobitex USDT shortlist for paper-only opportunity review."""
    # Opportunity discovery always uses the canonical Aggressive + Swing engine.
    # User risk settings are applied only when sizing and authorizing paper entries.
    engine_risk_profile = "aggressive"

    active_session = session.exec(
        _select(TradingBotPaperSession).where(
            TradingBotPaperSession.user_id == user.id,
            TradingBotPaperSession.status == "active",
        ).limit(1)
    ).first()
    if active_session is None:
        raise HTTPException(status_code=409, detail="active_paper_session_required")

    try:
        session_config = json.loads(active_session.config_json or "{}")
        if not isinstance(session_config, dict) or session_config.get("selected_account_mode", "paper") != "paper":
            raise HTTPException(status_code=409, detail="paper_account_mode_inactive")
        available_markets = available_nobitex_margin_symbols(_margin_market_catalog_for_user(session, user.id))
        config = json.loads(active_session.config_json or "{}")
        saved_preferences = config.get("opportunity_preferences") if isinstance(config, dict) else None
        preferences = (
            validate_opportunity_preferences(saved_preferences, available_symbols=available_markets, allow_legacy=True)
            if isinstance(saved_preferences, dict)
            else default_opportunity_preferences(available_markets)
        )
        if not isinstance(config, dict):
            config = {}
        if config.get("opportunity_preferences") != preferences:
            config["opportunity_preferences"] = preferences
            active_session.config_json = json.dumps(config, separators=(",", ":"), sort_keys=True)
            session.add(active_session)
            session.commit()
    except OpportunityPreferencesError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except (NobitexMarketDataError, ValueError, TypeError, json.JSONDecodeError):
        raise HTTPException(status_code=503, detail="nobitex_market_universe_unavailable") from None

    engine_risk_profile = preferences["analysis_risk_profile"]

    open_position_rows = session.exec(
        _select(TradingBotPaperPosition).where(
            TradingBotPaperPosition.user_id == user.id,
            TradingBotPaperPosition.session_id == active_session.id,
            TradingBotPaperPosition.status == "open",
        )
    ).all()
    active_symbols = {
        str(position.symbol).upper()
        for position in open_position_rows
        if getattr(position, "symbol", None)
    }

    # A completed scan is an immutable observation for this session/risk profile.
    # Reuse it for 185 seconds; the cross-user market-analysis cache below lasts
    # 180 seconds, so repeated clicks do not trigger duplicate expensive analysis.
    latest_scan = session.exec(
        _select(TradingBotPaperEvent)
        .where(
            TradingBotPaperEvent.user_id == user.id,
            TradingBotPaperEvent.session_id == active_session.id,
            TradingBotPaperEvent.event_type == "opportunity_scan",
        )
        .order_by(TradingBotPaperEvent.id.desc())
        .limit(1)
    ).first()
    if latest_scan is not None:
        try:
            cached_payload = json.loads(latest_scan.payload_json or "{}")
            scan_created_at = latest_scan.created_at
            if scan_created_at is not None and scan_created_at.tzinfo is None:
                scan_created_at = scan_created_at.replace(tzinfo=timezone.utc)
            cache_age = (
                (datetime.now(timezone.utc) - scan_created_at).total_seconds()
                if scan_created_at is not None else -1
            )
            expected_symbols = sorted(
                row["symbol"] for row in available_markets
                if row["symbol"] in preferences["symbols"]
            )
            cached_symbols = sorted(
                cached_payload.get("analysis_configuration", {}).get("symbols", [])
            )
            cache_ttl = 660 if cached_payload.get("scan_source") == "background" else 185
            if cached_payload.get("analysis_errors"):
                cache_ttl = min(cache_ttl, 60)
            if (
                0 <= cache_age < cache_ttl
                and cached_payload.get("scan_cache_version") == 9
                and cached_symbols == expected_symbols
                and cached_payload.get("analysis_configuration", {}).get("analyzer_timeframes") == preferences["timeframes"]
                and cached_payload.get("analysis_configuration", {}).get("direction_filter") == preferences["direction"]
                and cached_payload.get("analysis_configuration", {}).get("risk_profile") == engine_risk_profile
                and isinstance(cached_payload.get("ranked_candidates"), list)
                and isinstance(cached_payload.get("blocked_candidates"), list)
            ):
                return {
                    "ok": True,
                    "session_id": active_session.id,
                    "provider": "nobitex",
                    "market_type": "futures",
                    "quote_currency": "USDT",
                    **cached_payload,
                    "ranked_candidates": [
                        item for item in cached_payload.get("ranked_candidates", [])
                        if str(item.get("market_symbol") or "").upper() not in active_symbols
                    ],
                    "active_position_symbols": sorted(active_symbols),
                    "screenable_count": sum(1 for item in cached_payload.get("ranked_candidates", []) if str(item.get("market_symbol") or "").upper() not in active_symbols),
                    "cached": True,
                    "scan_at": scan_created_at.isoformat(),
                    "execution_authorized": False,
                    "note": (
                        "Cached analysis only. No exchange order or paper "
                        "position was created by this request."
                    ),
                }
        except (TypeError, ValueError, json.JSONDecodeError):
            logger.warning("[TradingBot] Cached opportunity scan could not be decoded (user_id=%s)", user.id)

    # Scan only the user's validated selection using Trademun's internal tickers.
    symbols = {
        row["ticker"]: row["symbol"]
        for row in available_markets
        if row["symbol"] in preferences["symbols"]
    }
    timeframes = tuple(preferences["timeframes"])
    from services.trading_bot_signal_provider import analyze_bot_symbol
    from services.trading_bot_signal_benchmark import load_opportunity_signal_report
    from services.trading_bot_opportunity_selector import rank_opportunity_candidates
    from services.trading_bot_shared_analysis_cache import (
        get_or_compute_shared_analysis,
        shared_analysis_cache_key,
    )

    cache_key = shared_analysis_cache_key(
        provider="nobitex",
        market_type="futures",
        symbols=list(symbols.values()),
        timeframes=list(timeframes),
        risk_profile=engine_risk_profile,
        strategy="swing",
    )

    def compute_market_analysis() -> dict[str, Any]:
        # Only a cache miss consumes the expensive-analysis rate limit.
        rate_limit_for(request, "trading_bot_paper_opportunities_ip", limit=20, window_sec=3600)
        rate_limit_user(request, "trading_bot_paper_opportunities_user", user.id, limit=1, window_sec=60)
        found: list[dict[str, Any]] = []
        errors: list[dict[str, str]] = []
        diagnostics: list[dict[str, Any]] = []
        for analyzer_ticker, market_symbol in symbols.items():
            try:
                result = analyze_bot_symbol(
                    analyzer_ticker,
                    timeframes=timeframes,
                    risk_profile=engine_risk_profile,
                    strategy="swing",
                )
                rows = result.get("candidates", [])
                if isinstance(rows, list):
                    for candidate in rows:
                        if (
                            isinstance(candidate, dict)
                            and candidate.get("ticker") == analyzer_ticker
                            and candidate.get("source") == "nobitex"
                            and candidate.get("market_type") == "futures"
                            and candidate.get("execution_authorized") is False
                        ):
                            found.append({**candidate, "market_symbol": market_symbol})
                rejected_rows = result.get("rejected", [])
                if isinstance(rejected_rows, list):
                    for rejected in rejected_rows:
                        if not isinstance(rejected, dict):
                            continue
                        rejected_timeframe = rejected.get("timeframe")
                        reason = rejected.get("reason")
                        if rejected_timeframe in timeframes and isinstance(reason, str) and reason:
                            diagnostic: dict[str, Any] = {
                                "symbol": market_symbol,
                                "timeframe": rejected_timeframe,
                                "reason": reason[:80],
                            }
                            engine = rejected.get("engine")
                            if isinstance(engine, dict):
                                diagnostic["engine"] = engine
                            diagnostics.append(diagnostic)
            except Exception as exc:
                logger.warning(
                    "[TradingBot] Paper opportunity analysis failed (symbol=%s, error=%s)",
                    market_symbol, type(exc).__name__,
                )
                errors.append({"symbol": market_symbol, "reason": "analysis_unavailable"})
                diagnostics.extend({
                    "symbol": market_symbol,
                    "timeframe": timeframe,
                    "reason": "analysis_unavailable",
                } for timeframe in timeframes)
        return {
            "candidates": found,
            "analysis_errors": errors,
            "analysis_diagnostics": diagnostics,
        }

    # All configuration and scan-state reads above are complete. Release
    # this request's read transaction before it can wait on the cross-process
    # analysis lock; the cache helper may roll back while polling for that lock.
    active_session_id = active_session.id
    session.commit()
    market_analysis, shared_analysis_cached = get_or_compute_shared_analysis(
        session,
        user_id=user.id,
        session_id=active_session_id,
        cache_key=cache_key,
        compute=compute_market_analysis,
        ttl_seconds=180,
    )
    market_by_symbol = {str(item.get("symbol") or "").upper(): item for item in available_markets}
    annotated_candidates: list[dict[str, Any]] = []
    for candidate in market_analysis["candidates"]:
        market_symbol = str(candidate.get("market_symbol") or "").upper()
        market_info = market_by_symbol.get(market_symbol)
        direction = str(candidate.get("direction") or "").lower()
        side_key = "buy_enabled" if direction == "long" else "sell_enabled" if direction == "short" else ""
        side_enabled = bool(market_info and side_key and market_info.get(side_key) is True)
        annotated_candidates.append({
            **candidate,
            "market_side_enabled": side_enabled,
            "market_side_reason": None if side_enabled else "market_side_disabled",
        })
    candidates = filter_candidate_directions(annotated_candidates, preferences["direction"])
    analysis_errors = market_analysis["analysis_errors"]
    analysis_diagnostics = market_analysis["analysis_diagnostics"]

    signal_report, historical_benchmark_source = load_opportunity_signal_report(
        session,
        remote_url=settings.TRADING_BOT_BENCHMARK_URL,
        api_key=settings.TRADING_BOT_BENCHMARK_API_KEY or settings.ADMIN_API_KEY,
    )
    report_meta = signal_report.get("meta", {}) if isinstance(signal_report, dict) else {}
    historical_sample_size = int(report_meta.get("sample_size") or 0)
    historical_requested_sample_size = int(report_meta.get("requested_sample_size") or 500)
    ranked = rank_opportunity_candidates(
        candidates,
        signal_report,
        min_group_samples=20,
    )
    # Never offer another entry for an underlying market that already has an open
    # paper position, regardless of timeframe or direction.
    ranked_candidates: list[dict[str, Any]] = []
    invalid_geometry_candidates: list[dict[str, Any]] = []
    active_market_candidates: list[dict[str, Any]] = []
    for item in ranked["ranked_candidates"]:
        market_symbol = str(item.get("market_symbol") or "").upper()
        if market_symbol in active_symbols:
            active_market_candidates.append(item)
            continue
        try:
            entry_price = Decimal(str(item.get("price")))
            stop_price = Decimal(str(item.get("stop_loss")))
            side = str(item.get("direction") or "").lower()
            geometry_valid = (
                entry_price.is_finite() and stop_price.is_finite()
                and entry_price > 0 and stop_price > 0
                and ((side == "long" and stop_price < entry_price)
                     or (side == "short" and stop_price > entry_price))
            )
        except (InvalidOperation, TypeError, ValueError):
            geometry_valid = False
        if geometry_valid:
            ranked_candidates.append(item)
        else:
            invalid_geometry_candidates.append({
                **item,
                "screening_reasons": list(item.get("screening_reasons") or []) + ["stop_loss_geometry_invalid"],
            })
    filtered_candidate_count = len(ranked_candidates)
    market_side_blocked_count = sum(1 for item in ranked_candidates if item.get("market_side_enabled") is False)
    scan_time = datetime.now(timezone.utc)
    scan_event_key = f"opportunity-scan:{active_session.id}:{int(scan_time.timestamp() * 1000)}"
    scan_payload = {
        "scan_cache_version": 9,
        "risk_profile": engine_risk_profile,
        "analysis_configuration": {
            "provider": "nobitex",
            "requested_source": "nobitex",
            "market_type": "futures",
            "risk_profile": engine_risk_profile,
            "risk_profile_scope": "analysis_engine",
            "strategy": "swing",
            "symbols": list(symbols.values()),
            "analyzer_timeframes": list(timeframes),
            "direction_filter": preferences["direction"],
            "selected_symbol_count": len(symbols),
            "selected_timeframe_count": len(timeframes),
            "execution_mode": "paper_only",
        },
        "timeframes": list(timeframes),
        "candidate_count": ranked["candidate_count"],
        "screenable_count": filtered_candidate_count,
        "market_side_blocked_count": market_side_blocked_count,
        "blocked_count": ranked["blocked_count"] + len(invalid_geometry_candidates) + len(active_market_candidates),
        "analysis_error_count": len(analysis_errors),
        "analysis_attempt_count": 0 if shared_analysis_cached else len(symbols) * len(timeframes),
        "shared_analysis_cached": shared_analysis_cached,
        "opportunity_preferences": preferences,
        "historical_sample_size": historical_sample_size,
        "historical_requested_sample_size": historical_requested_sample_size,
        "historical_benchmark_source": historical_benchmark_source,
        "analysis_diagnostics": analysis_diagnostics,
        # Keep the complete, already-screened result in the audit event so the
        # exact scan can be restored after a page refresh without re-analysis.
        "ranked_candidates": ranked_candidates,
        "blocked_candidates": ranked["blocked_candidates"] + invalid_geometry_candidates + active_market_candidates,
        "active_position_symbols": sorted(active_symbols),
        "analysis_errors": analysis_errors,
        "execution_authorized": False,
    }
    session.add(TradingBotPaperEvent(
        user_id=user.id,
        session_id=active_session.id,
        position_id=None,
        event_key=scan_event_key,
        event_type="opportunity_scan",
        payload_json=json.dumps(scan_payload, separators=(",", ":"), sort_keys=True),
        created_at=scan_time,
    ))
    session.commit()
    return {
        "ok": True,
        "session_id": active_session.id,
        "provider": "nobitex",
        "market_type": "futures",
        "quote_currency": "USDT",
        "risk_profile": engine_risk_profile,
        "analysis_configuration": scan_payload["analysis_configuration"],
        "timeframes": list(timeframes),
        "ranked_candidates": ranked_candidates,
        "blocked_candidates": ranked["blocked_candidates"] + invalid_geometry_candidates + active_market_candidates,
        "active_position_symbols": sorted(active_symbols),
        "candidate_count": ranked["candidate_count"],
        "screenable_count": filtered_candidate_count,
        "market_side_blocked_count": market_side_blocked_count,
        "blocked_count": ranked["blocked_count"] + len(invalid_geometry_candidates) + len(active_market_candidates),
        "analysis_errors": analysis_errors,
        "analysis_attempt_count": 0 if shared_analysis_cached else len(symbols) * len(timeframes),
        "historical_sample_size": historical_sample_size,
        "historical_requested_sample_size": historical_requested_sample_size,
        "historical_benchmark_source": historical_benchmark_source,
        "analysis_diagnostics": analysis_diagnostics,
        "cached": shared_analysis_cached,
        "scan_at": scan_time.isoformat(),
        "execution_authorized": False,
        "note": (
            "Analysis and historical benchmark ranking only. This endpoint does not "
            "verify current account delegation, order-book execution costs, or margin "
            "capacity and cannot create a paper or live order."
        ),
    }



@router.get("/paper/execution-costs")
def get_paper_execution_costs(
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    row = session.exec(
        _select(TradingBotPaperSession).where(
            TradingBotPaperSession.user_id == user.id,
            TradingBotPaperSession.status == "active",
        ).limit(1)
    ).first()
    if row is None:
        raise HTTPException(status_code=409, detail="active_paper_session_required")
    try:
        config = json.loads(row.config_json or "{}")
        costs = config.get("paper_execution_costs") if isinstance(config, dict) else None
        if not isinstance(costs, dict) or costs.get("cost_source") != "user_estimate":
            costs = None
    except (ValueError, TypeError, json.JSONDecodeError):
        raise HTTPException(status_code=409, detail="paper_session_config_invalid") from None
    return {
        "ok": True,
        "session_id": row.id,
        "execution_costs": costs,
        "configured": costs is not None,
        "automation_enabled": False,
        "execution_authorized": False,
    }


@router.put("/paper/execution-costs")
def update_paper_execution_costs(
    body: PaperExecutionCostRequest,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    rate_limit_for(request, "trading_bot_paper_costs_ip", limit=10, window_sec=3600)
    rate_limit_user(request, "trading_bot_paper_costs_user", user.id, limit=5, window_sec=3600)
    row = session.exec(
        _select(TradingBotPaperSession).where(
            TradingBotPaperSession.user_id == user.id,
            TradingBotPaperSession.status == "active",
        ).with_for_update().limit(1)
    ).first()
    if row is None:
        raise HTTPException(status_code=409, detail="active_paper_session_required")
    try:
        costs = validate_paper_execution_costs(
            fee_rate=body.fee_rate,
            exit_slippage_rate=body.exit_slippage_rate,
        )
        config = json.loads(row.config_json or "{}")
        if not isinstance(config, dict):
            raise ValueError("invalid_config")
        costs["saved_at"] = datetime.now(timezone.utc).isoformat()
        config["paper_execution_costs"] = costs
        config["mode"] = "paper"
        config["execution_authorized"] = False
        row.config_json = json.dumps(config, separators=(",", ":"), sort_keys=True)
        row.updated_at = datetime.now(timezone.utc)
        session.add(row)
        session.commit()
        session.refresh(row)
    except PaperExecutionCostError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except (ValueError, TypeError, json.JSONDecodeError):
        session.rollback()
        raise HTTPException(status_code=422, detail="invalid_paper_execution_costs") from None
    return {
        "ok": True,
        "session_id": row.id,
        "execution_costs": costs,
        "automation_enabled": False,
        "execution_authorized": False,
    }


@router.get("/paper/risk-settings")
def get_paper_risk_settings(
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Return the user's persisted paper-only risk limits."""
    row = session.exec(
        _select(TradingBotPaperSession).where(
            TradingBotPaperSession.user_id == user.id,
            TradingBotPaperSession.status == "active",
        ).limit(1)
    ).first()
    if row is None:
        raise HTTPException(status_code=409, detail="active_paper_session_required")
    max_positions_cap = 10 if user.is_admin else 5
    max_daily_cap = 20 if user.is_admin else 10
    try:
        config = json.loads(row.config_json or "{}")
        saved = config.get("risk_settings")
        persisted = isinstance(saved, dict)
        if not persisted:
            equity = Decimal(row.initial_equity)
            saved = {
                "risk_profile": "conservative",
                "allocation_usdt": format(equity, "f"),
                "max_margin_per_trade_usdt": format(equity * Decimal("0.10"), "f"),
                "max_margin_per_trade_pct": "10",
                "max_margin_per_trade_mode": "percentage",
                "risk_per_trade_pct": "1",
                "max_daily_loss_pct": "3",
                "max_concurrent_positions": 2,
                "max_daily_trades": max_daily_cap,
                "max_leverage": 3,
                "risk_acknowledged": False,
            }
        else:
            saved = dict(saved)
            legacy_positions = saved.get("max_concurrent_positions")
            legacy_daily_trades = saved.get("max_daily_trades")
            if isinstance(legacy_positions, int) and not isinstance(legacy_positions, bool):
                saved["max_concurrent_positions"] = min(legacy_positions, max_positions_cap)
            if isinstance(legacy_daily_trades, int) and not isinstance(legacy_daily_trades, bool):
                saved["max_daily_trades"] = min(legacy_daily_trades, max_daily_cap)
        normalized = validate_paper_risk_settings(
            saved, initial_equity=row.initial_equity,
            require_risk_acknowledgement=False,
            max_allowed_concurrent_positions=max_positions_cap,
            max_allowed_daily_trades=max_daily_cap,
        )
        if persisted:
            normalized_config = {
                key: value for key, value in normalized.items()
                if key not in {"enabled", "execution_authorized"}
            }
            if any(saved.get(key) != value for key, value in normalized_config.items()):
                config["risk_settings"] = normalized_config
                row.config_json = json.dumps(config, separators=(",", ":"), sort_keys=True)
                row.updated_at = datetime.now(timezone.utc)
                session.add(row)
                session.commit()
    except (ValueError, TypeError, json.JSONDecodeError):
        raise HTTPException(status_code=409, detail="paper_risk_settings_invalid") from None
    return {
        "ok": True,
        "session_id": row.id,
        "risk_settings": normalized,
        "max_allowed_concurrent_positions": max_positions_cap,
        "max_allowed_daily_trades": max_daily_cap,
        "persisted": persisted,
        "automation_enabled": False,
        "execution_authorized": False,
    }


@router.put("/paper/risk-settings")
def update_paper_risk_settings(
    body: PaperRiskSettingsRequest,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Persist validated paper risk limits; this does not enable automation."""
    rate_limit_for(request, "trading_bot_paper_risk_ip", limit=10, window_sec=3600)
    rate_limit_user(request, "trading_bot_paper_risk_user", user.id, limit=5, window_sec=3600)
    row = session.exec(
        _select(TradingBotPaperSession).where(
            TradingBotPaperSession.user_id == user.id,
            TradingBotPaperSession.status == "active",
        ).with_for_update().limit(1)
    ).first()
    if row is None:
        raise HTTPException(status_code=409, detail="active_paper_session_required")
    max_positions_cap = 10 if user.is_admin else 5
    max_daily_cap = 20 if user.is_admin else 10
    try:
        settings = validate_paper_risk_settings(
            body.model_dump(), initial_equity=row.initial_equity,
            max_allowed_concurrent_positions=max_positions_cap,
            max_allowed_daily_trades=max_daily_cap,
        )
        config = json.loads(row.config_json or "{}")
        if not isinstance(config, dict):
            raise ValueError("invalid_config")
        config["risk_settings"] = {key: value for key, value in settings.items() if key not in {"enabled", "execution_authorized"}}
        config["mode"] = "paper"
        config["execution_authorized"] = False
        row.config_json = json.dumps(config, separators=(",", ":"), sort_keys=True)
        row.updated_at = datetime.now(timezone.utc)
        session.add(row)
        session.commit()
        session.refresh(row)
    except PaperRiskError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except (ValueError, TypeError, json.JSONDecodeError):
        session.rollback()
        raise HTTPException(status_code=422, detail="invalid_paper_risk_settings") from None
    _record_paper_api_event(
        session,
        user_id=user.id,
        event_type="risk_settings_updated",
        payload={"risk_settings": settings, "execution_authorized": False},
    )
    return {
        "ok": True,
        "session_id": row.id,
        "risk_settings": settings,
        "max_allowed_concurrent_positions": max_positions_cap,
        "max_allowed_daily_trades": max_daily_cap,
        "automation_enabled": False,
        "execution_authorized": False,
    }


@router.get("/paper/risk-status")
def get_paper_daily_risk_status(
    session_id: int,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Read the stored Tehran-day baseline used by the paper daily-loss guard."""
    rate_limit_user(request, "trading_bot_paper_risk_status_user", user.id, limit=30, window_sec=60)
    try:
        risk_status = read_daily_paper_baseline(
            session, user_id=user.id, session_id=session_id
        )
    except PaperDailyRiskError as exc:
        code = str(exc)
        if code == "paper_session_not_found":
            raise HTTPException(status_code=404, detail=code) from None
        raise HTTPException(status_code=409, detail=code) from None
    worker_runtime = _paper_worker_runtime_status(datetime.now(timezone.utc))
    return {
        "ok": True,
        "session_id": session_id,
        "daily_risk": {
            **risk_status,
            "paper_position_worker_enabled": settings.TRADING_BOT_PAPER_POSITION_WORKER_ENABLED,
            "paper_auto_entry_worker_enabled": _paper_auto_entry_worker_configured(),
            "paper_scheduler_runtime_status": worker_runtime["scheduler"]["status"],
            "paper_position_worker_runtime_status": worker_runtime["workers"]["trading_bot_paper_position_management"]["status"],
            "paper_quote_exit_worker_runtime_status": worker_runtime["workers"]["trading_bot_paper_quote_exit_manager"]["status"],
            "paper_quote_exit_worker_last_completed_at": worker_runtime["workers"]["trading_bot_paper_quote_exit_manager"]["last_completed_at"],
            "paper_last_quote_observed_at": worker_runtime["workers"]["trading_bot_paper_quote_exit_manager"]["last_quote_observed_at"],
            "paper_auto_entry_worker_runtime_status": worker_runtime["workers"]["trading_bot_paper_auto_entry"]["status"],
            "paper_auto_entry_worker_last_completed_at": worker_runtime["workers"]["trading_bot_paper_auto_entry"]["last_completed_at"],
        },
        "execution_authorized": False,
    }


@router.post("/paper/risk-preview")
def preview_paper_position_size(
    body: PaperRiskPreviewRequest,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Calculate a risk-capped size preview without reserving funds or opening a position."""
    rate_limit_user(request, "trading_bot_paper_preview_user", user.id, limit=20, window_sec=60)
    row = session.exec(
        _select(TradingBotPaperSession).where(
            TradingBotPaperSession.user_id == user.id,
            TradingBotPaperSession.status == "active",
        ).limit(1)
    ).first()
    if row is None:
        raise HTTPException(status_code=409, detail="active_paper_session_required")
    try:
        config = json.loads(row.config_json or "{}")
        settings = config.get("risk_settings") if isinstance(config, dict) else None
        costs = config.get("paper_execution_costs") if isinstance(config, dict) else None
        if not isinstance(settings, dict):
            raise HTTPException(status_code=409, detail="paper_risk_settings_required")
        # Risk preview is read-only: allow a clearly labelled conservative
        # estimate for legacy sessions that predate cost confirmation. Entry
        # and auto-entry still require an explicitly confirmed cost profile.
        if isinstance(costs, dict) and costs.get("cost_source") == "user_estimate" and costs.get("user_confirmed") is True:
            fee_rate = costs.get("fee_rate", "0.0013")
            slippage_rate = costs.get("exit_slippage_rate", "0.0005")
            cost_assumptions_confirmed = True
        else:
            fee_rate = "0.0013"
            slippage_rate = "0.0005"
            cost_assumptions_confirmed = False
        from services.trading_bot_paper_entry import get_paper_open_position_totals

        _open_count, _trades_today, committed_margin = get_paper_open_position_totals(
            session,
            user_id=user.id,
            session_id=row.id,
            now=datetime.now(timezone.utc),
        )
        effective_leverage = body.leverage
        market_max_leverage = None
        personal_limits_checked = False
        delegation_check = None
        if body.market_symbol:
            # Account market capabilities are cached per user for 60s; the
            # delegation-limit endpoint below remains a fresh account check.
            catalog = _margin_market_catalog_for_user(session, user.id)
            markets = catalog.get("markets") if isinstance(catalog, dict) else None
            market = next(
                (
                    item for item in markets or []
                    if isinstance(item, dict) and item.get("symbol") == body.market_symbol
                ),
                None,
            )
            if market is None or market.get("market_active") is not True:
                raise HTTPException(status_code=409, detail="paper_market_not_available")
            exchange_side = "buy" if body.side == "long" else "sell"
            if market.get(f"{exchange_side}_enabled") is not True:
                raise HTTPException(status_code=409, detail="market_side_not_verified")
            try:
                market_max_leverage = Decimal(str(market.get("max_leverage")))
            except (InvalidOperation, TypeError, ValueError):
                market_max_leverage = Decimal("0")
            if not market_max_leverage.is_finite() or market_max_leverage <= 0:
                raise HTTPException(status_code=409, detail="paper_market_leverage_unknown")

            credential = get_nobitex_credential(session, user_id=user.id)
            if credential is not None and credential.status == "active":
                client = build_exchange_client_for_user(session, user_id=user.id)
                session.close()
                delegation_payload = client.get_delegation_limit(body.market_symbol)
                market = evaluate_user_delegation(market, delegation_payload)
                personal_limits_checked = True

            if body.leverage > market_max_leverage:
                raise HTTPException(status_code=409, detail="requested_leverage_exceeds_market_limit")
            effective_leverage = body.leverage
            if personal_limits_checked:
                delegation_check = validate_margin_leverage(
                    market,
                    side=exchange_side,
                    leverage=body.leverage,
                    risk_profile=str(settings.get("risk_profile", "conservative")),
                    allow_below_profile_min=True,
                )
                if delegation_check.get("valid") is not True:
                    effective_leverage = Decimal("0")
            if effective_leverage < 1:
                raise HTTPException(
                    status_code=409,
                    detail="paper_account_margin_constraint:leverage_or_delegation_capacity_unavailable",
                )

        preview = calculate_paper_position_size(
            settings,
            initial_equity=row.current_equity,
            allocation_equity=row.initial_equity,
            committed_margin=committed_margin,
            entry_price=body.entry_price,
            stop_loss=body.stop_loss,
            side=body.side,
            leverage=effective_leverage,
            max_allowed_concurrent_positions=10 if user.is_admin else 5,
            max_allowed_daily_trades=20 if user.is_admin else 10,
            fee_rate=fee_rate,
            entry_slippage_rate=slippage_rate,
            exit_slippage_rate=slippage_rate,
        )
        if body.market_symbol:
            try:
                with requests.Session() as public_session:
                    market_rules = fetch_public_market_rules(
                        session=public_session, symbol=body.market_symbol
                    )
                minimum_notional = USER_OBSERVED_MARGIN_MIN_NOTIONAL_USDT
                preview_notional = Decimal(str(preview["notional_usdt"]))
                preview = {
                    **preview,
                    "market_rules_checked": True,
                    "market_rules_source": "user_observed_nobitex_margin_ui",
                    "options_min_order_reference_usdt": (
                        str(market_rules.min_notional) if market_rules.min_notional is not None else None
                    ),
                    "market_minimum_enforced": True,
                    "market_minimum_status": "user_observed_ui_rule",
                    "margin_min_notional_usdt": str(minimum_notional),
                    "min_order_notional_usdt": str(minimum_notional),
                    "order_minimum_passed": preview_notional >= minimum_notional,
                    "minimum_shortfall_usdt": str(
                        max(Decimal("0"), minimum_notional - preview_notional)
                    ),
                }
            except NobitexMarketRulesError:
                preview = {
                    **preview,
                    "market_rules_checked": False,
                    "market_rules_source": None,
                    "options_min_order_reference_usdt": None,
                    "market_minimum_enforced": True,
                    "market_minimum_status": "user_observed_ui_rule",
                    "margin_min_notional_usdt": str(USER_OBSERVED_MARGIN_MIN_NOTIONAL_USDT),
                    "min_order_notional_usdt": str(USER_OBSERVED_MARGIN_MIN_NOTIONAL_USDT),
                    "order_minimum_passed": (
                        Decimal(str(preview["notional_usdt"])) >= USER_OBSERVED_MARGIN_MIN_NOTIONAL_USDT
                    ),
                    "minimum_shortfall_usdt": str(max(
                        Decimal("0"),
                        USER_OBSERVED_MARGIN_MIN_NOTIONAL_USDT - Decimal(str(preview["notional_usdt"])),
                    )),
                }
    except PaperRiskError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
        _raise_credential_error(exc)
    except NobitexMarketDataError:
        raise HTTPException(status_code=503, detail="paper_market_metadata_unavailable") from None
    except (ValueError, TypeError, json.JSONDecodeError):
        raise HTTPException(status_code=409, detail="paper_risk_settings_invalid") from None
    if body.market_symbol:
        preview = {
            **preview,
            "requested_leverage": body.leverage,
            "effective_leverage": effective_leverage,
            "market_max_leverage": str(market_max_leverage),
            "personal_limits_checked": personal_limits_checked,
            "delegation_limit": (
                str(delegation_check["delegation_limit"])
                if delegation_check is not None else None
            ),
            "delegation_limit_unit": (
                delegation_check["limit_unit"]
                if delegation_check is not None else None
            ),
        }
    return {
        "ok": True,
        "session_id": row.id,
        "preview": preview,
        "cost_assumptions": {
            "fee_rate_per_side": fee_rate,
            "slippage_rate_per_side": slippage_rate,
            "confirmed": cost_assumptions_confirmed,
            "source": "saved_user_estimate" if cost_assumptions_confirmed else "conservative_default_estimate",
        },
        "execution_authorized": False,
    }


@router.get("/paper/positions/{position_id}/close-preview")
def preview_paper_position_close_quote(
    position_id: int,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Return a read-only estimate from fresh visible order-book depth."""
    rate_limit_for(request, "trading_bot_paper_close_preview_ip", limit=60, window_sec=3600)
    rate_limit_user(request, "trading_bot_paper_close_preview_user", user.id, limit=20, window_sec=60)
    try:
        quote = preview_paper_position_close(
            session,
            user_id=user.id,
            position_id=position_id,
        )
        return {"ok": True, "quote": quote, "execution_authorized": False}
    except PaperCloseError as exc:
        code = str(exc)
        if code in {
            "paper_position_not_found",
            "active_paper_session_required",
            "paper_execution_cost_profile_required",
            "paper_orderbook_snapshot_stale",
            "paper_close_orderbook_depth_unavailable",
            "paper_close_partial_below_exchange_minimum",
        }:
            raise HTTPException(status_code=409, detail=code) from None
        raise HTTPException(status_code=422, detail=code) from None
    except PaperPersistenceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except PaperTradeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except PaperOrderBookError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None


@router.post("/paper/positions/{position_id}/close")
def close_paper_position(
    position_id: int,
    body: PaperCloseRequest,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Manually close all available paper depth; partial depth remains open explicitly."""
    rate_limit_for(request, "trading_bot_paper_close_ip", limit=20, window_sec=3600)
    rate_limit_user(request, "trading_bot_paper_close_user", user.id, limit=10, window_sec=60)
    active_session = session.exec(
        _select(TradingBotPaperSession).where(
            TradingBotPaperSession.user_id == user.id,
            TradingBotPaperSession.status == "active",
        ).limit(1)
    ).first()
    if active_session is None:
        raise HTTPException(status_code=409, detail="active_paper_session_required")
    try:
        active_config = json.loads(active_session.config_json or "{}")
    except (TypeError, ValueError, json.JSONDecodeError):
        raise HTTPException(status_code=409, detail="paper_session_config_invalid") from None
    if not isinstance(active_config, dict) or active_config.get("selected_account_mode", "paper") != "paper":
        raise HTTPException(status_code=409, detail="paper_account_mode_inactive")
    try:
        result = close_paper_position_manually(
            session,
            user_id=user.id,
            position_id=position_id,
            idempotency_key=body.idempotency_key,
        )
        return {"ok": True, **result}
    except PaperCloseError as exc:
        code = str(exc)
        if code in {
            "paper_position_not_found",
            "paper_position_not_open",
            "active_paper_session_required",
            "paper_execution_cost_profile_required",
            "paper_orderbook_snapshot_stale",
            "paper_close_orderbook_depth_unavailable",
            "paper_close_partial_below_exchange_minimum",
        }:
            raise HTTPException(status_code=409, detail=code) from None
        raise HTTPException(status_code=422, detail=code) from None
    except PaperPersistenceError as exc:
        _record_paper_api_event(
            session,
            user_id=user.id,
            event_type="paper_close_rejected",
            payload={
                "error_code": str(exc)[:80],
                "position_id": position_id,
                "stage": "persistence",
            },
        )
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except PaperOrderBookError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    except PaperTradeError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.put("/paper/auto-entry")
def update_paper_auto_entry(
    body: PaperAutoEntryRequest,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Pause or resume scheduled paper entries; active Demo sessions default to enabled."""
    rate_limit_for(request, "trading_bot_paper_auto_entry_ip", limit=10, window_sec=3600)
    rate_limit_user(request, "trading_bot_paper_auto_entry_user", user.id, limit=5, window_sec=3600)
    row = session.exec(
        _select(TradingBotPaperSession).where(
            TradingBotPaperSession.user_id == user.id,
            TradingBotPaperSession.status == "active",
        ).with_for_update().limit(1)
    ).first()
    if row is None:
        raise HTTPException(status_code=409, detail="active_paper_session_required")
    try:
        config = json.loads(row.config_json or "{}")
        if not isinstance(config, dict):
            raise ValueError("invalid_config")
        # Idempotency applies only after an explicit persisted activation.
        # A missing flag must not bypass risk/cost/worker prerequisites on
        # the first activation request.
        current_active = (
            config.get("selected_account_mode", "paper") == "paper"
            and config.get("paper_auto_entry_enabled") is True
        )
        if current_active is (body.active is True) and config.get("mode") == "paper" and config.get("execution_authorized") is False and (body.active is False or config.get("selected_account_mode", "paper") == "paper"):
            session.rollback()
            return {"ok": True, "session_id": row.id, "paper_auto_entry_enabled": current_active, "changed": False, "scheduler_worker_must_be_enabled": True, "position_worker_must_be_enabled": settings.TRADING_BOT_PAPER_POSITION_WORKER_ENABLED, "execution_authorized": False, "live_order_submitted": False}
        if body.active is True:
            if config.get("selected_account_mode", "paper") != "paper":
                raise HTTPException(status_code=409, detail="paper_account_mode_inactive")
            risk = config.get("risk_settings")
            costs = config.get("paper_execution_costs")
            if not isinstance(risk, dict):
                raise HTTPException(status_code=409, detail="paper_risk_settings_required")
            if (
                not isinstance(costs, dict)
                or costs.get("cost_source") != "user_estimate"
                or costs.get("user_confirmed") is not True
            ):
                raise HTTPException(status_code=409, detail="paper_execution_cost_profile_required")
            try:
                validate_paper_risk_settings(
                    risk, initial_equity=row.initial_equity,
                    max_allowed_concurrent_positions=10 if user.is_admin else 5,
                    max_allowed_daily_trades=20 if user.is_admin else 10,
                )
                normalized_costs = validate_paper_execution_costs(
                    fee_rate=costs.get("fee_rate"),
                    exit_slippage_rate=costs.get("exit_slippage_rate"),
                )
                markets = available_nobitex_margin_symbols(_margin_market_catalog_for_user(session, user.id))
                saved_preferences = config.get("opportunity_preferences")
                preferences = (
                    validate_opportunity_preferences(saved_preferences, available_symbols=markets, allow_legacy=True)
                    if isinstance(saved_preferences, dict)
                    else default_opportunity_preferences(markets)
                )
            except (PaperRiskError, PaperExecutionCostError, OpportunityPreferencesError, NobitexMarketDataError, ValueError, TypeError):
                raise HTTPException(status_code=409, detail="paper_auto_entry_prerequisites_invalid") from None
            if not settings.TRADING_BOT_PAPER_POSITION_WORKER_ENABLED:
                raise HTTPException(status_code=503, detail="paper_position_worker_not_enabled")
            if config.get("paper_kill_switch_active") is True:
                raise HTTPException(status_code=409, detail="paper_kill_switch_active")
            # Paper entries use public Nobitex candles, market status and order-book depth.
            # A private READ credential is only needed for wallet/account views, not simulation.
            config["paper_execution_costs"] = normalized_costs
            config["opportunity_preferences"] = preferences
        config["paper_auto_entry_enabled"] = body.active is True
        config["mode"] = "paper"
        config["execution_authorized"] = False
        row.config_json = json.dumps(config, separators=(",", ":"), sort_keys=True)
        row.updated_at = datetime.now(timezone.utc)
        session.add(row)
        session.commit()
        session.refresh(row)
    except HTTPException:
        session.rollback()
        raise
    except (ValueError, TypeError, json.JSONDecodeError):
        session.rollback()
        raise HTTPException(status_code=409, detail="paper_session_config_invalid") from None
    _record_paper_api_event(
        session,
        user_id=user.id,
        event_type="paper_auto_entry_toggled",
        payload={"active": config["paper_auto_entry_enabled"], "execution_authorized": False},
    )
    return {
        "ok": True,
        "session_id": row.id,
        "paper_auto_entry_enabled": config["paper_auto_entry_enabled"],
        "changed": True,
        "scheduler_worker_must_be_enabled": True,
        "position_worker_must_be_enabled": settings.TRADING_BOT_PAPER_POSITION_WORKER_ENABLED,
        "execution_authorized": False,
        "live_order_submitted": False,
    }


@router.put("/paper/kill-switch")
def update_paper_kill_switch(
    body: PaperKillSwitchRequest,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Stop or resume new paper entries; existing paper positions remain managed."""
    rate_limit_for(request, "trading_bot_paper_kill_switch_ip", limit=10, window_sec=3600)
    rate_limit_user(request, "trading_bot_paper_kill_switch_user", user.id, limit=10, window_sec=3600)
    row = session.exec(
        _select(TradingBotPaperSession).where(
            TradingBotPaperSession.user_id == user.id,
            TradingBotPaperSession.status == "active",
        ).with_for_update().limit(1)
    ).first()
    if row is None:
        raise HTTPException(status_code=409, detail="active_paper_session_required")
    try:
        config = json.loads(row.config_json or "{}")
        if not isinstance(config, dict):
            raise ValueError("invalid_config")
        config["paper_kill_switch_active"] = body.active is True
        config["mode"] = "paper"
        config["execution_authorized"] = False
        row.config_json = json.dumps(config, separators=(",", ":"), sort_keys=True)
        row.updated_at = datetime.now(timezone.utc)
        session.add(row)
        session.commit()
        session.refresh(row)
    except (ValueError, TypeError, json.JSONDecodeError):
        session.rollback()
        raise HTTPException(status_code=409, detail="paper_session_config_invalid") from None
    _record_paper_api_event(
        session,
        user_id=user.id,
        event_type="paper_kill_switch_toggled",
        payload={"active": config["paper_kill_switch_active"], "execution_authorized": False},
    )
    return {
        "ok": True,
        "session_id": row.id,
        "paper_kill_switch_active": config["paper_kill_switch_active"],
        "new_entries_stopped": config["paper_kill_switch_active"],
        "existing_positions_managed": True,
        "execution_authorized": False,
    }


@router.post("/paper/positions/open")
def open_confirmed_paper_position(
    body: PaperEntryRequest,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Open one explicitly confirmed paper position after fresh server-side checks."""
    def enforce_new_entry_limits() -> None:
        rate_limit_for(request, "trading_bot_paper_entry_ip", limit=10, window_sec=3600)
        rate_limit_user(request, "trading_bot_paper_entry_user", user.id, limit=5, window_sec=60)

    try:
        result = create_confirmed_paper_entry(
            session,
            user_id=user.id,
            market_symbol=body.market_symbol,
            timeframe=body.timeframe,
            leverage=body.leverage,
            idempotency_key=body.idempotency_key,
            before_new_entry=enforce_new_entry_limits,
        )
        return {"ok": True, **result}
    except PaperDailyRiskError as exc:
        _record_paper_api_event(
            session, user_id=user.id, event_type="paper_entry_rejected",
            payload={"error_code": str(exc)[:80], "market_symbol": body.market_symbol,
                     "timeframe": body.timeframe, "stage": "daily_risk"},
        )
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except PaperEntryError as exc:
        code = str(exc)
        reason = code.split(":", 1)[0][:80]
        blocked_reasons = (
            [item[:80] for item in code.split(":", 1)[1].split(",") if item][:20]
            if code.startswith("paper_entry_blocked:") else []
        )
        _record_paper_api_event(
            session, user_id=user.id, event_type="paper_entry_rejected",
            payload={"error_code": reason, "blocked_reasons": blocked_reasons,
                     "market_symbol": body.market_symbol, "timeframe": body.timeframe,
                     "leverage": str(body.leverage), "stage": "entry_validation"},
        )
        if code.startswith("paper_entry_blocked:"):
            raise HTTPException(status_code=409, detail=code) from None
        if code in {
            "active_paper_session_required",
            "paper_account_mode_inactive",
            "paper_risk_settings_required",
            "paper_execution_cost_profile_required",
            "paper_candidate_not_available",
            "paper_market_not_publicly_available",
            "paper_orderbook_snapshot_stale",
            "insufficient_orderbook_depth",
            "existing_position_margin_unknown",
            "paper_position_already_open",
        }:
            raise HTTPException(status_code=409, detail=code) from None
        raise HTTPException(status_code=422, detail=code) from None
    except NobitexApiKeyError as exc:
        _record_paper_api_event(
            session, user_id=user.id, event_type="paper_entry_rejected",
            payload={"error_code": str(exc)[:80], "market_symbol": body.market_symbol,
                     "timeframe": body.timeframe, "stage": "exchange_read"},
        )
        _raise_credential_error(exc)
    except CredentialEncryptionError:
        _record_paper_api_event(
            session, user_id=user.id, event_type="paper_entry_rejected",
            payload={"error_code": "credential_encryption_error", "stage": "credential"},
        )
        raise HTTPException(status_code=503, detail="credential_encryption_error") from None
    except (NobitexMarketDataError, PaperOrderBookError) as exc:
        _record_paper_api_event(
            session, user_id=user.id, event_type="paper_entry_rejected",
            payload={"error_code": str(exc)[:80], "market_symbol": body.market_symbol,
                     "timeframe": body.timeframe, "stage": "market_data"},
        )
        raise HTTPException(status_code=503, detail=str(exc)) from None
    except (PaperEntryGuardError, PaperRiskError, PaperTradeError) as exc:
        _record_paper_api_event(
            session, user_id=user.id, event_type="paper_entry_rejected",
            payload={"error_code": str(exc)[:80], "market_symbol": body.market_symbol,
                     "timeframe": body.timeframe, "stage": "risk_validation"},
        )
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except PaperPersistenceError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except TradingBotCredentialError as exc:
        _record_paper_api_event(
            session, user_id=user.id, event_type="paper_entry_rejected",
            payload={"error_code": str(exc)[:80], "market_symbol": body.market_symbol,
                     "timeframe": body.timeframe, "stage": "credential"},
        )
        _raise_credential_error(exc)
    except HTTPException:
        raise
    except Exception as exc:
        session.rollback()
        error_reference = uuid4().hex[:12]
        logger.exception(
            "[TradingBot] Unexpected paper entry failure (reference=%s, user_id=%s, symbol=%s, timeframe=%s, error_type=%s)",
            error_reference, user.id, body.market_symbol, body.timeframe, type(exc).__name__,
        )
        _record_paper_api_event(
            session,
            user_id=user.id,
            event_type="paper_entry_rejected",
            payload={
                "error_code": type(exc).__name__[:80],
                "error_reference": error_reference,
                "market_symbol": body.market_symbol,
                "timeframe": body.timeframe,
                "stage": "unexpected",
            },
        )
        raise HTTPException(
            status_code=500,
            detail="paper_entry_unexpected_failure",
            headers={"X-TradingBot-Error-Reference": error_reference},
        ) from None


@router.get("/paper/report")
def get_paper_performance_report(
    session_id: int,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
):
    """Return tenant-scoped simulated performance metrics for one paper session."""
    rate_limit_user(request, "trading_bot_paper_report_user", user.id, limit=30, window_sec=60)
    owner_session = session.exec(
        _select(TradingBotPaperSession).where(
            TradingBotPaperSession.id == session_id,
            TradingBotPaperSession.user_id == user.id,
        )
    ).first()
    if owner_session is None:
        raise HTTPException(status_code=404, detail="paper_session_not_found")

    report_end = datetime.now(timezone.utc)
    report_start = report_end - timedelta(days=30)
    positions = session.exec(
        _select(TradingBotPaperPosition)
        .where(
            TradingBotPaperPosition.user_id == user.id,
            TradingBotPaperPosition.session_id == session_id,
            or_(
                TradingBotPaperPosition.status == "open",
                TradingBotPaperPosition.opened_at >= report_start,
                TradingBotPaperPosition.closed_at >= report_start,
            ),
        )
        .order_by(TradingBotPaperPosition.closed_at.asc())
        .limit(5000)
    ).all()
    report_position_ids = _select(TradingBotPaperPosition.id).where(
        TradingBotPaperPosition.user_id == user.id,
        TradingBotPaperPosition.session_id == session_id,
        or_(
            TradingBotPaperPosition.status == "open",
            TradingBotPaperPosition.opened_at >= report_start,
            TradingBotPaperPosition.closed_at >= report_start,
        ),
    )
    fills = session.exec(
        _select(TradingBotPaperFill)
        .where(
            TradingBotPaperFill.user_id == user.id,
            TradingBotPaperFill.session_id == session_id,
            TradingBotPaperFill.position_id.in_(report_position_ids),
        )
        .order_by(TradingBotPaperFill.created_at.asc())
        .limit(20000)
    ).all()
    period_open_equity_contribution = Decimal("0")
    period_open_equity_complete = True
    period_open_unrealized_pnl = Decimal("0")
    period_open_unrealized_complete = True
    for position in positions:
        if position.status != "open":
            continue
        opened_at = position.opened_at
        if opened_at is None:
            period_open_equity_complete = False
        else:
            # An old open position already affected equity before this report
            # window. Its current net contribution cannot reconstruct the
            # position's equity contribution at the period boundary.
            if opened_at.tzinfo is None:
                opened_at = opened_at.replace(tzinfo=timezone.utc)
            if opened_at < report_start:
                period_open_equity_complete = False
        try:
            # net_equity_pnl includes partial realized PnL plus remaining net
            # unrealized PnL after estimated exit costs. This is the position's
            # contribution to account equity, not the unrealized-PnL field.
            net_equity_value = Decimal(str(position.net_equity_pnl))
            if not net_equity_value.is_finite():
                raise InvalidOperation
            period_open_equity_contribution += net_equity_value
        except (InvalidOperation, TypeError, ValueError):
            period_open_equity_complete = False
        try:
            # Keep the displayed unrealized figure separate from the net
            # account-equity contribution and from already-realized partial PnL.
            unrealized_value = Decimal(str(position.unrealized_pnl))
            if not unrealized_value.is_finite():
                raise InvalidOperation
            period_open_unrealized_pnl += unrealized_value
        except (InvalidOperation, TypeError, ValueError):
            period_open_unrealized_complete = False
    if not period_open_equity_complete:
        # Keep the report available, but make drawdown unavailable rather than
        # silently replacing a corrupt open-position value with zero.
        period_open_equity_contribution = None
    if not period_open_unrealized_complete:
        period_open_unrealized_pnl = None
    report = build_paper_performance_report(
        positions,
        fills,
        initial_equity=owner_session.initial_equity,
        realized_pnl=owner_session.realized_pnl,
        unrealized_pnl=period_open_unrealized_pnl,
        current_equity=owner_session.current_equity,
        open_equity_contribution=period_open_equity_contribution,
        open_equity_contribution_complete=period_open_equity_complete,
        period_days=30,
        period_start=report_start,
        period_end=report_end,
    )
    report["session_initial_equity"] = str(owner_session.initial_equity)
    return {
        "ok": True,
        "session_id": session_id,
        "report": report,
        "execution_authorized": False,
    }


class MainDryRunPreviewRequest(BaseModel):
    symbol: str
    side: Literal["long", "short"]
    entry_price: float = Field(gt=0)
    stop_loss: float = Field(gt=0)
    take_profits: list[float] | None = None
    leverage: float = Field(default=1.0, ge=1, le=10)
    margin_usdt: float = Field(gt=0)
    amount_step: float = Field(default=0.0001, gt=0)
    price_step: float = Field(default=0.01, gt=0)
    min_notional: float = Field(default=5.0, ge=0)
    fee_rate_per_side: float = Field(default=0.0013, ge=0, le=0.05)
    order_book_snapshot: dict[str, Any] | None = None
    account_snapshot: dict[str, Any] | None = None
    market: dict[str, Any] | None = None
    use_live_read_only_snapshot: bool = False


@router.post("/main/dry-run-preview")
def main_dry_run_preview(
    body: MainDryRunPreviewRequest,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Strictly read-only dry-run preview of a manual main-account entry."""
    from datetime import datetime, timezone
    from decimal import Decimal
    from core.contracts import TIMEFRAME_SPECS
    from services.trading_bot_main_orchestrator import (
        MainManualGatePolicy,
        run_manual_entry_cycle,
    )
    from services.trading_bot_main_preflight import MainAccountPreflightError
    from services.trading_bot_main_snapshot_adapter import fetch_live_read_only_dry_run_snapshots
    from services.trading_bot_paper_orderbook import fetch_nobitex_paper_orderbook

    symbol = body.symbol.strip().upper()
    if not symbol:
        raise HTTPException(status_code=422, detail="invalid_symbol")
    if symbol.endswith("USDT") and len(symbol) > 4:
        src_currency = symbol[:-4]
        dst_currency = "USDT"
    else:
        src_currency = symbol
        dst_currency = "USDT"

    price_step = Decimal(str(body.price_step))
    entry_price = round_price_to_step(
        Decimal(str(body.entry_price)),
        price_step,
        direction="up" if body.side == "long" else "down",
    )
    stop_loss = round_price_to_step(
        Decimal(str(body.stop_loss)),
        price_step,
        direction="down" if body.side == "long" else "up",
    )
    if body.side == "long" and stop_loss >= entry_price:
        raise HTTPException(status_code=422, detail="invalid_stop_loss_direction")
    if body.side == "short" and stop_loss <= entry_price:
        raise HTTPException(status_code=422, detail="invalid_stop_loss_direction")

    tp_rounding_direction = "up" if body.side == "long" else "down"
    if body.take_profits is None:
        risk = abs(entry_price - stop_loss)
        if body.side == "long":
            tps_dec = [
                round_price_to_step(entry_price + risk * Decimal(str(m)), price_step, direction=tp_rounding_direction)
                for m in (1, 2, 3)
            ]
        else:
            tps_dec = [
                round_price_to_step(entry_price - risk * Decimal(str(m)), price_step, direction=tp_rounding_direction)
                for m in (1, 2, 3)
            ]
    else:
        if len(body.take_profits) != 3:
            raise HTTPException(status_code=422, detail="take_profits_must_have_3_targets")
        tps_dec = [
            round_price_to_step(Decimal(str(tp)), price_step, direction=tp_rounding_direction)
            for tp in body.take_profits
        ]
    tps = [float(tp) for tp in tps_dec]

    leverage = Decimal(str(body.leverage))
    margin_usdt = Decimal(str(body.margin_usdt))
    fee_rate = Decimal(str(body.fee_rate_per_side))
    notional_usdt = margin_usdt * leverage
    amount_step = Decimal(str(body.amount_step))
    min_notional = Decimal(str(body.min_notional))
    try:
        position_size = round_quantity_down(notional_usdt / entry_price, amount_step)
    except NobitexMarketRulesError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    exchange_side = "buy" if body.side == "long" else "sell"

    snapshot = body.account_snapshot if isinstance(body.account_snapshot, dict) else {}
    market_input = body.market if isinstance(body.market, dict) else {}
    market = {
        "symbol": symbol,
        "src_currency": src_currency,
        "dst_currency": dst_currency,
        "market_active": market_input.get("market_active", True),
        "pool_status": market_input.get("pool_status", "active"),
        "buy_enabled": market_input.get("buy_enabled", True),
        "sell_enabled": market_input.get("sell_enabled", True),
        "max_leverage": market_input.get("max_leverage", float(leverage)),
    }

    settings_input = snapshot.get("settings") if isinstance(snapshot.get("settings"), dict) else {}
    settings_payload = {
        "symbols": settings_input.get("symbols", [symbol]),
        "direction": settings_input.get("direction", body.side),
        "max_leverage": settings_input.get("max_leverage", str(leverage)),
        "allocation_usdt": settings_input.get("allocation_usdt", str(margin_usdt)),
        "max_margin_per_trade_usdt": settings_input.get("max_margin_per_trade_usdt", str(margin_usdt)),
        "max_concurrent_positions": settings_input.get("max_concurrent_positions", 1),
        "risk_per_trade_pct": settings_input.get("risk_per_trade_pct", "2.0"),
        "max_daily_loss_pct": settings_input.get("max_daily_loss_pct", "5.0"),
        "fee_rate": settings_input.get("fee_rate", str(fee_rate)),
    }

    margin_wallet_payload = snapshot.get("margin_wallet_payload") or {
        "status": "ok",
        "simulated_input": True,
        "wallets": [{"currency": "usdt", "activeBalance": str(margin_usdt)}],
    }
    positions_payload = snapshot.get("positions_payload") or {
        "status": "ok",
        "hasNext": False,
        "positions": [],
    }
    past_positions_payload = snapshot.get("past_positions_payload") or {
        "status": "ok",
        "hasNext": False,
        "positions": [],
    }
    default_limit = notional_usdt if exchange_side == "buy" else position_size
    delegation_payload = snapshot.get("delegation_payload") or {
        "status": "ok",
        "limits": {exchange_side: [{"leverage": str(leverage), "limit": str(default_limit)}]},
    }
    open_margin_orders = snapshot.get("open_margin_orders", 0)
    order_book_snapshot = body.order_book_snapshot
    if body.use_live_read_only_snapshot:
        settings_row = session.exec(
            _select(TradingBotMainSettings).where(
                TradingBotMainSettings.user_id == user.id
            )
        ).first()
        if settings_row is None:
            raise HTTPException(status_code=409, detail="main_settings_required")
        try:
            stored_settings = json.loads(settings_row.settings_json or "{}")
            if not isinstance(stored_settings, dict):
                raise ValueError("invalid_main_settings_storage")
            settings_payload = normalize_main_trading_settings(
                stored_settings,
                is_admin=bool(user.is_admin),
                valid_timeframes=set(TIMEFRAME_SPECS),
            )
        except (TypeError, ValueError, json.JSONDecodeError, MainTradingSettingsError):
            raise HTTPException(status_code=409, detail="main_settings_require_review") from None
        if symbol not in settings_payload["symbols"]:
            raise HTTPException(status_code=409, detail="main_symbol_not_selected")
        if settings_payload["direction"] not in {"both", body.side}:
            raise HTTPException(status_code=409, detail="main_direction_not_selected")
        try:
            market_catalog = _fresh_main_margin_market_catalog(session, user.id)
            available_markets = available_nobitex_margin_symbols(market_catalog)
            market_row = next(
                (row for row in available_markets if row.get("symbol") == symbol),
                None,
            )
            if market_row is None:
                raise HTTPException(status_code=409, detail="main_market_selection_requires_update")
            with requests.Session() as market_rules_session:
                market_rules = fetch_public_market_rules(
                    session=market_rules_session,
                    symbol=symbol,
                    force_refresh=True,
                )
            if market_rules.price_step is None:
                raise HTTPException(status_code=503, detail="main_market_price_precision_unavailable")
            price_step = market_rules.price_step
            amount_step = market_rules.amount_step
            min_notional = USER_OBSERVED_MARGIN_MIN_NOTIONAL_USDT
            entry_price = round_price_to_step(
                Decimal(str(body.entry_price)),
                price_step,
                direction="up" if body.side == "long" else "down",
            )
            stop_loss = round_price_to_step(
                Decimal(str(body.stop_loss)),
                price_step,
                direction="down" if body.side == "long" else "up",
            )
            try:
                position_size = round_quantity_down(notional_usdt / entry_price, amount_step)
            except NobitexMarketRulesError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from None
            tp_rounding_direction = "up" if body.side == "long" else "down"
            if body.take_profits is None:
                risk = abs(entry_price - stop_loss)
                if body.side == "long":
                    tps_dec = [
                        round_price_to_step(entry_price + risk * Decimal(str(m)), price_step, direction=tp_rounding_direction)
                        for m in (1, 2, 3)
                    ]
                else:
                    tps_dec = [
                        round_price_to_step(entry_price - risk * Decimal(str(m)), price_step, direction=tp_rounding_direction)
                        for m in (1, 2, 3)
                    ]
            else:
                tps_dec = [
                    round_price_to_step(Decimal(str(tp)), price_step, direction=tp_rounding_direction)
                    for tp in body.take_profits
                ]
            tps = [float(tp) for tp in tps_dec]
            client = _load_user_nobitex_client_for_main(user.id)
            orderbook = fetch_nobitex_paper_orderbook(market_row["ticker"], depth=20)
            raw_orderbook = {
                "bids": [[str(price), str(quantity)] for price, quantity in orderbook.bids],
                "asks": [[str(price), str(quantity)] for price, quantity in orderbook.asks],
                "lastUpdate": int(orderbook.observed_at.timestamp() * 1000),
            }
            live_snap = fetch_live_read_only_dry_run_snapshots(
                client,
                symbol=symbol,
                settings=settings_payload,
                raw_orderbook=raw_orderbook,
            )
        except HTTPException:
            raise
        except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
            _raise_credential_error(exc)
        except (NobitexMarketDataError, OpportunityPreferencesError, PaperOrderBookError, ValueError, TypeError):
            raise HTTPException(status_code=409, detail="main_live_preflight_snapshot_unavailable") from None
        except Exception:
            logger.error("[TradingBot] Main dry-run snapshot failed (user_id=%s, symbol=%s)", user.id, symbol)
            raise HTTPException(status_code=502, detail="main_live_preflight_unavailable") from None
        market = {
            **market_row,
            "src_currency": symbol.removesuffix("USDT"),
            "dst_currency": "USDT",
        }
        fee_rate = Decimal(str(settings_payload["fee_rate"]))
        live_book = live_snap.get("order_book_snapshot")
        if not isinstance(live_book, dict):
            raise HTTPException(status_code=409, detail="main_live_orderbook_unavailable")
        try:
            executable_reference = Decimal(
                str(live_book.get("best_ask" if exchange_side == "buy" else "best_bid"))
            )
            max_entry_drift_pct = Decimal(str(settings_payload.get("slippage_rate", "0.0005"))) * Decimal("100")
        except (InvalidOperation, TypeError, ValueError):
            raise HTTPException(status_code=409, detail="main_live_orderbook_invalid") from None
        if not executable_reference.is_finite() or executable_reference <= 0:
            raise HTTPException(status_code=409, detail="main_live_orderbook_invalid")
        if abs(entry_price - executable_reference) / executable_reference * Decimal("100") > max_entry_drift_pct:
            raise HTTPException(status_code=409, detail="main_entry_price_drift_exceeded")
        margin_wallet_payload = live_snap["margin_wallet_payload"]
        positions_payload = live_snap["positions_payload"]
        past_positions_payload = live_snap["past_positions_payload"]
        delegation_payload = live_snap["delegation_payload"]
        open_margin_orders = live_snap["open_margin_orders"]
        order_book_snapshot = live_book

    risk_estimate = {
        "entry_price": str(entry_price),
        "stop_loss_price": str(stop_loss),
        "notional_usdt": str(notional_usdt),
        "required_margin_usdt": str(margin_usdt),
        "fee_rate_per_side": str(fee_rate),
    }

    preflight_kwargs = {
        "market": market,
        "direction": body.side,
        "leverage": str(leverage),
        "settings": settings_payload,
        "margin_wallet_payload": margin_wallet_payload,
        "positions_payload": positions_payload,
        "past_positions_payload": past_positions_payload,
        "delegation_payload": delegation_payload,
        "open_margin_orders": open_margin_orders,
        "now": datetime.now(timezone.utc),
        "order_book_snapshot": order_book_snapshot,
        "risk_estimate": risk_estimate,
        "max_order_book_age_seconds": 15,
    }
    oco_plan_kwargs = {
        "side": body.side,
        "position_liability": str(position_size),
        "current_price": str(entry_price),
        "stop_price": str(stop_loss),
        "take_profit_prices": [str(tp) for tp in tps],
        "amount_step": str(amount_step),
        "price_step": str(price_step),
        "min_notional": str(min_notional),
        "liability_in_order": "0",
    }

    try:
        cycle = run_manual_entry_cycle(
            policy=MainManualGatePolicy(),
            user_id=str(user.id),
            manual_approval_confirmed=False,
            dry_run=True,
            order_margin_usdt=body.margin_usdt,
            preflight_kwargs=preflight_kwargs,
            oco_plan_kwargs=oco_plan_kwargs,
        )
    except (MainAccountPreflightError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None

    pf = cycle.get("preflight") or {}
    fee_rate_per_side_pct = float(fee_rate * Decimal("100"))
    round_trip_fee_pct = float(fee_rate * Decimal("200"))
    estimated_round_trip_fee_usdt = float(notional_usdt * fee_rate * Decimal("2"))
    account_preflight = pf.get("checks") if isinstance(pf.get("checks"), dict) else {}
    raw_free_margin = pf.get("free_margin_usdt")
    if raw_free_margin in (None, ""):
        raw_free_margin = account_preflight.get("free_margin_usdt")
    available_margin_dec: Decimal | None = None
    if raw_free_margin not in (None, ""):
        try:
            available_margin_dec = Decimal(str(raw_free_margin))
        except (InvalidOperation, ValueError, TypeError):
            available_margin_dec = None
    insufficient_margin = bool(available_margin_dec is not None and margin_usdt > available_margin_dec)
    margin_shortfall_dec = (margin_usdt - available_margin_dec) if (available_margin_dec is not None and margin_usdt > available_margin_dec) else Decimal("0")

    return {
        "ok": True,
        "status": cycle["status"],
        "preflight": {
            "account_preflight_passed": pf.get("account_preflight_passed", False),
            "order_book_checked": pf.get("order_book_checked", False),
            "order_book_blocker": pf.get("order_book_blocker"),
            "final_risk_checked": pf.get("final_risk_checked", False),
            "final_risk_blocker": pf.get("final_risk_blocker"),
            "ready_for_manual_review": pf.get("ready_for_manual_review", False),
            "execution_authorized": False,
            "live_orders_enabled": False,
            "checks": pf.get("checks", {}),
        },
        "gate": {
            "allowed": False,
            "blocker": (cycle.get("gate") or {}).get("blocker") or "execution_not_authorized",
        },
        "plan": {
            "symbol": symbol,
            "direction": body.side,
            "entry_price": float(entry_price),
            "stop_loss": float(stop_loss),
            "leverage": float(leverage),
            "margin_usdt": float(margin_usdt),
            "notional_usdt": float(notional_usdt),
            "position_size": float(position_size),
            "fee_rate_per_side_pct": fee_rate_per_side_pct,
            "round_trip_fee_pct": round_trip_fee_pct,
            "estimated_round_trip_fee_usdt": estimated_round_trip_fee_usdt,
            "take_profits": tps,
            "oco_legs": cycle.get("oco_plan", []),
            "available_margin_usdt": format(available_margin_dec, "f") if available_margin_dec is not None else None,
            "min_notional_usdt": format(min_notional, "f"),
            "insufficient_margin": insufficient_margin,
            "margin_shortfall_usdt": format(margin_shortfall_dec, "f"),
        },
        "order_submitted": False,
        "execution_authorized": False,
        "live_orders_enabled": False,
        "withdrawals_enabled": False,
        "mode": "semi_auto",
        "manual_approval_required": True,
        "audit_events": cycle.get("audit_events", []),
    }


@router.get("/main/gate-status")
def get_main_gate_status(
    user: User = Depends(get_current_user_detached),
) -> dict[str, Any]:
    """Return read-only Main/Live manual gate defaults and safety locks."""
    from services.trading_bot_main_orchestrator import load_main_manual_gate_policy_from_env

    policy = load_main_manual_gate_policy_from_env()
    return {
        "ok": True,
        "user_id": str(user.id),
        "execution_authorized": policy.execution_authorized,
        "live_orders_enabled": policy.live_orders_enabled,
        "mode": policy.mode,
        "manual_approval_required": policy.manual_approval_required,
        "withdrawals_enabled": policy.withdrawals_enabled,
        "allowed_user_count": len(policy.allowed_user_ids),
        "allowed_symbol_count": len(policy.allowed_symbols),
        "allow_all_subscribers": policy.allow_all_subscribers,
        "allow_all_settings_symbols": policy.allow_all_settings_symbols,
        "max_margin_per_order": str(policy.max_margin_per_order) if policy.max_margin_per_order is not None else None,
        "trade_allowlist_locked": not (policy.execution_authorized and policy.live_orders_enabled),
        "owner_activation_required": not policy.execution_authorized,
    }


class MainManualEntryRequest(MainDryRunPreviewRequest):
    idempotency_key: str = Field(
        min_length=8,
        max_length=128,
        pattern=r"^[A-Za-z0-9._:-]{8,128}$",
    )
    manual_approval_confirmed: bool = False

def _load_user_nobitex_client_for_main(user_id: Any) -> Any:
    """Load and decrypt the user's active saved Nobitex client using existing repo helpers."""
    from api.database import engine
    from sqlmodel import Session as _SqlSession

    with _SqlSession(engine) as db_session:
        row = get_nobitex_credential(db_session, user_id=user_id)
        if row is None or getattr(row, "status", None) != "active":
            raise HTTPException(
                status_code=409,
                detail={
                    "blocker": "nobitex_api_key_not_configured",
                    "execution_authorized": False,
                    "live_orders_enabled": False,
                },
            )
        try:
            return build_exchange_client_for_user(db_session, user_id=user_id)
        except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
            if str(exc) == "nobitex_not_connected":
                raise HTTPException(
                    status_code=409,
                    detail={
                        "blocker": "nobitex_api_key_not_configured",
                        "execution_authorized": False,
                        "live_orders_enabled": False,
                    },
                ) from None
            _raise_credential_error(exc)


def _resolve_main_execution_callbacks(
    *,
    user: User,
    body: MainManualEntryRequest,
    client_loader: Any = None,
    amount_step: Decimal | None = None,
) -> dict[str, Any]:
    """Resolve live exchange callbacks for a main-account manual entry."""
    client = client_loader(user.id) if client_loader is not None else _load_user_nobitex_client_for_main(user.id)
    raw_perms = getattr(client, "_granted_permissions", ())
    permissions = {str(item).strip().upper() for item in raw_perms}
    if "WITHDRAW" in permissions:
        raise HTTPException(
            status_code=403,
            detail={
                "blocker": "nobitex_api_key_withdraw_permission_forbidden",
                "execution_authorized": False,
                "live_orders_enabled": False,
            },
        )
    if "READ" not in permissions:
        raise HTTPException(
            status_code=403,
            detail={
                "blocker": "nobitex_api_key_read_permission_required",
                "execution_authorized": False,
                "live_orders_enabled": False,
            },
        )
    if "TRADE" not in permissions:
        raise HTTPException(
            status_code=403,
            detail={
                "blocker": "nobitex_api_key_trade_permission_required",
                "execution_authorized": False,
                "live_orders_enabled": False,
            },
        )

    sym_upper = body.symbol.strip().upper()
    if sym_upper.endswith("USDT") and len(sym_upper) > 4:
        src_c = sym_upper[:-4].lower()
        dst_c = "usdt"
    else:
        src_c = sym_upper.lower()
        dst_c = "usdt"

    exchange_side = "buy" if body.side == "long" else "sell"
    entry_amount_value = (
        Decimal(str(body.margin_usdt))
        * Decimal(str(body.leverage))
        / Decimal(str(body.entry_price))
    )
    if amount_step is not None:
        entry_amount_value = round_quantity_down(entry_amount_value, amount_step)
    entry_amount = format(entry_amount_value, "f")

    def _submit_entry_fn(
        *,
        amount: Any = None,
        price: Any = None,
        leverage: Any = None,
        side: str | None = None,
        **_: Any,
    ) -> dict[str, Any]:
        resp = client.add_margin_order(
            src_currency=src_c,
            dst_currency=dst_c,
            side=side or exchange_side,
            amount=str(amount if amount is not None else entry_amount),
            price=str(price if price is not None else body.entry_price),
            leverage=str(leverage if leverage is not None else body.leverage),
        )
        order_id = None
        if isinstance(resp, dict):
            order_obj = resp.get("order")
            if isinstance(order_obj, dict):
                order_id = order_obj.get("id")
            if order_id is None:
                order_id = resp.get("order_id") or resp.get("id")
        return {**(resp if isinstance(resp, dict) else {"raw": resp}), "order_id": order_id}

    def _submit_oco_leg_fn(leg: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(leg, dict):
            raise NobitexApiKeyError("oco_leg_payload_invalid")
        position_id = leg.get("position_id")
        if isinstance(position_id, bool) or not isinstance(position_id, int) or position_id <= 0:
            raise NobitexApiKeyError("oco_position_id_invalid")
        kwargs: dict[str, Any] = {
            "position_id": position_id,
            "amount": str(leg.get("amount")),
            "price": str(leg.get("price")),
            "mode": "oco",
            "stop_price": str(leg.get("stopPrice")),
            "stop_limit_price": str(leg.get("stopLimitPrice")),
        }
        return client.close_position(**kwargs)

    def _fetch_active_positions() -> list[dict[str, Any]]:
        payload = client.list_positions(status="active", dst_currency="usdt")
        if (
            not isinstance(payload, dict)
            or payload.get("status") != "ok"
            or payload.get("hasNext") is True
            or not isinstance(payload.get("positions"), list)
        ):
            raise NobitexApiKeyError("main_positions_incomplete")
        return payload["positions"]

    return {
        "submit_entry_fn": _submit_entry_fn,
        "fetch_order_fn": lambda order_id: client.get_order_by_id(
            order_id,
            src_currency=src_c,
            dst_currency=dst_c,
        ),
        "fetch_positions_fn": _fetch_active_positions,
        "submit_oco_leg_fn": _submit_oco_leg_fn,
    }


_MAIN_NEW_ENTRIES_PAUSED = False


def is_main_new_entries_paused() -> bool:
    return bool(_MAIN_NEW_ENTRIES_PAUSED)


def set_main_new_entries_paused(paused: bool) -> bool:
    global _MAIN_NEW_ENTRIES_PAUSED
    _MAIN_NEW_ENTRIES_PAUSED = bool(paused)
    return _MAIN_NEW_ENTRIES_PAUSED


class AdminEmergencyPauseRequest(BaseModel):
    paused: bool


@router.get("/admin/emergency-pause")
def get_admin_emergency_pause(
    _admin=Depends(require_admin),
) -> dict[str, Any]:
    return {
        "ok": True,
        "paused": is_main_new_entries_paused(),
        "mode": "semi_auto",
        "withdrawals_enabled": False,
    }


@router.post("/admin/emergency-pause")
def update_admin_emergency_pause(
    body: AdminEmergencyPauseRequest,
    _admin=Depends(require_admin),
) -> dict[str, Any]:
    paused = set_main_new_entries_paused(body.paused)
    return {
        "ok": True,
        "paused": paused,
        "mode": "semi_auto",
        "withdrawals_enabled": False,
    }

@router.post("/main/manual-entry")
def main_manual_entry(
    body: MainManualEntryRequest,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Gated live manual entry using server-fetched account and market snapshots."""
    if is_main_new_entries_paused():
        raise HTTPException(
            status_code=423,
            detail="main_new_entries_paused_by_admin",
        )
    from datetime import datetime, timedelta, timezone
    from decimal import Decimal
    from core.contracts import TIMEFRAME_SPECS
    from services.trading_bot_main_orchestrator import (
        load_main_manual_gate_policy_from_env,
        run_manual_entry_cycle,
    )
    from services.trading_bot_main_preflight import (
        MainAccountPreflightError,
        build_main_account_preflight,
    )
    from services.trading_bot_main_order_ledger import (
        MainOrderLedgerError,
        claim_main_order_submission,
        create_pending_main_order,
        mark_main_order_rejected,
        mark_main_order_submission_unknown,
        mark_main_order_submitted,
    )
    from services.trading_bot_main_snapshot_adapter import fetch_live_read_only_dry_run_snapshots
    from services.trading_bot_paper_orderbook import fetch_nobitex_paper_orderbook

    policy = load_main_manual_gate_policy_from_env()
    if not policy.execution_authorized or not policy.live_orders_enabled:
        raise HTTPException(
            status_code=403,
            detail={
                "blocker": "execution_not_authorized",
                "execution_authorized": False,
                "live_orders_enabled": False,
            },
        )
    if not body.manual_approval_confirmed:
        raise HTTPException(
            status_code=403,
            detail={
                "blocker": "manual_approval_not_confirmed",
                "execution_authorized": policy.execution_authorized,
                "live_orders_enabled": policy.live_orders_enabled,
            },
        )
    if has_unresolved_user_main_orders(session, user_id=int(user.id)):
        raise HTTPException(
            status_code=409,
            detail={"blocker": "main_order_reconciliation_required"},
        )

    client = _load_user_nobitex_client_for_main(user.id)

    symbol = body.symbol.strip().upper()
    if not symbol:
        raise HTTPException(status_code=422, detail="invalid_symbol")

    settings_row = session.exec(
        _select(TradingBotMainSettings).where(
            TradingBotMainSettings.user_id == user.id
        )
    ).first()
    if settings_row is None:
        raise HTTPException(status_code=409, detail="main_settings_required")
    try:
        stored_settings = json.loads(settings_row.settings_json or "{}")
        if not isinstance(stored_settings, dict):
            raise ValueError("invalid_main_settings_storage")
        settings_payload = normalize_main_trading_settings(
            stored_settings,
            is_admin=bool(user.is_admin),
            valid_timeframes=set(TIMEFRAME_SPECS),
        )
    except (TypeError, ValueError, json.JSONDecodeError, MainTradingSettingsError):
        raise HTTPException(status_code=409, detail="main_settings_require_review") from None

    if symbol not in settings_payload["symbols"]:
        raise HTTPException(status_code=409, detail="main_symbol_not_selected")
    if settings_payload["direction"] not in {"both", body.side}:
        raise HTTPException(status_code=409, detail="main_direction_not_selected")

    try:
        market_catalog = _fresh_main_margin_market_catalog(session, user.id)
        available_markets = available_nobitex_margin_symbols(market_catalog)
    except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
        _raise_credential_error(exc)
    except (NobitexMarketDataError, OpportunityPreferencesError, ValueError, TypeError):
        raise HTTPException(status_code=503, detail="main_market_universe_unavailable") from None

    market_row = next(
        (row for row in available_markets if row.get("symbol") == symbol),
        None,
    )
    if market_row is None:
        raise HTTPException(status_code=409, detail="main_market_selection_requires_update")
    try:
        with requests.Session() as market_rules_session:
            market_rules = fetch_public_market_rules(
                session=market_rules_session,
                symbol=symbol,
                force_refresh=True,
            )
    except NobitexMarketRulesError:
        raise HTTPException(status_code=503, detail="main_market_rules_unavailable") from None
    price_step = market_rules.price_step
    amount_step = market_rules.amount_step
    min_notional = USER_OBSERVED_MARGIN_MIN_NOTIONAL_USDT
    if price_step is None:
        raise HTTPException(status_code=503, detail="main_market_price_precision_unavailable")

    raw_entry_price = Decimal(str(body.entry_price))
    raw_stop_loss = Decimal(str(body.stop_loss))
    entry_price = round_price_to_step(
        raw_entry_price,
        price_step,
        direction="up" if body.side == "long" else "down",
    )
    stop_loss = round_price_to_step(
        raw_stop_loss,
        price_step,
        direction="down" if body.side == "long" else "up",
    )
    if entry_price != raw_entry_price or stop_loss != raw_stop_loss:
        raise HTTPException(status_code=409, detail="main_market_precision_changed_review_again")
    if body.side == "long" and stop_loss >= entry_price:
        raise HTTPException(status_code=422, detail="invalid_stop_loss_direction")
    if body.side == "short" and stop_loss <= entry_price:
        raise HTTPException(status_code=422, detail="invalid_stop_loss_direction")

    leverage = Decimal(str(body.leverage))
    margin_usdt = Decimal(str(body.margin_usdt))
    fee_rate = Decimal(str(settings_payload["fee_rate"]))
    notional_usdt = margin_usdt * leverage
    try:
        position_size = round_quantity_down(notional_usdt / entry_price, amount_step)
    except NobitexMarketRulesError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    exchange_side = "buy" if body.side == "long" else "sell"

    try:
        callbacks = _resolve_main_execution_callbacks(
            user=user,
            body=body,
            client_loader=lambda _user_id: client,
            amount_step=amount_step,
        )
        orderbook = fetch_nobitex_paper_orderbook(market_row["ticker"], depth=20)
        raw_orderbook = {
            "bids": [[str(price), str(quantity)] for price, quantity in orderbook.bids],
            "asks": [[str(price), str(quantity)] for price, quantity in orderbook.asks],
            "lastUpdate": int(orderbook.observed_at.timestamp() * 1000),
        }
        live_snapshot = fetch_live_read_only_dry_run_snapshots(
            client,
            symbol=symbol,
            settings=settings_payload,
            raw_orderbook=raw_orderbook,
        )
    except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
        _raise_credential_error(exc)
    except (PaperOrderBookError, ValueError, TypeError):
        raise HTTPException(status_code=409, detail="main_live_preflight_snapshot_unavailable") from None
    except Exception:
        logger.error(
            "[TradingBot] Main manual-entry snapshot failed (user_id=%s, symbol=%s)",
            user.id,
            symbol,
        )
        raise HTTPException(status_code=502, detail="main_live_preflight_unavailable") from None

    book = live_snapshot.get("order_book_snapshot")
    if not isinstance(book, dict):
        raise HTTPException(status_code=409, detail="main_live_orderbook_unavailable")
    try:
        executable_reference = Decimal(
            str(book.get("best_ask" if exchange_side == "buy" else "best_bid"))
        )
        max_entry_drift_pct = Decimal(str(settings_payload.get("slippage_rate", "0.0005"))) * Decimal("100")
    except (InvalidOperation, TypeError, ValueError):
        raise HTTPException(status_code=409, detail="main_live_orderbook_invalid") from None
    if not executable_reference.is_finite() or executable_reference <= 0:
        raise HTTPException(status_code=409, detail="main_live_orderbook_invalid")
    entry_drift_pct = abs(entry_price - executable_reference) / executable_reference * Decimal("100")
    if entry_drift_pct > max_entry_drift_pct:
        raise HTTPException(status_code=409, detail="main_entry_price_drift_exceeded")

    tp_rounding_direction = "up" if body.side == "long" else "down"
    if body.take_profits is None:
        risk = abs(entry_price - stop_loss)
        if body.side == "long":
            tps_dec = [
                round_price_to_step(entry_price + risk * Decimal(str(m)), price_step, direction=tp_rounding_direction)
                for m in (1, 2, 3)
            ]
        else:
            tps_dec = [
                round_price_to_step(entry_price - risk * Decimal(str(m)), price_step, direction=tp_rounding_direction)
                for m in (1, 2, 3)
            ]
    else:
        if len(body.take_profits) != 3:
            raise HTTPException(status_code=422, detail="take_profits_must_have_3_targets")
        raw_take_profits = [Decimal(str(tp)) for tp in body.take_profits]
        tps_dec = [
            round_price_to_step(tp, price_step, direction=tp_rounding_direction)
            for tp in raw_take_profits
        ]
        if tps_dec != raw_take_profits:
            raise HTTPException(status_code=409, detail="main_market_precision_changed_review_again")
    tps = [float(tp) for tp in tps_dec]

    market = {
        **market_row,
        "src_currency": symbol.removesuffix("USDT"),
        "dst_currency": "USDT",
    }
    risk_estimate = {
        "entry_price": str(entry_price),
        "stop_loss_price": str(stop_loss),
        "notional_usdt": str(notional_usdt),
        "required_margin_usdt": str(margin_usdt),
        "fee_rate_per_side": str(fee_rate),
    }
    preflight_kwargs = {
        "market": market,
        "direction": body.side,
        "leverage": str(leverage),
        "settings": settings_payload,
        "margin_wallet_payload": live_snapshot["margin_wallet_payload"],
        "positions_payload": live_snapshot["positions_payload"],
        "past_positions_payload": live_snapshot["past_positions_payload"],
        "delegation_payload": live_snapshot["delegation_payload"],
        "open_margin_orders": live_snapshot["open_margin_orders"],
        "now": datetime.now(timezone.utc),
        "order_book_snapshot": live_snapshot["order_book_snapshot"],
        "risk_estimate": risk_estimate,
        "max_order_book_age_seconds": 15,
    }
    oco_plan_kwargs = {
        "side": body.side,
        "position_liability": str(position_size),
        "current_price": str(entry_price),
        "stop_price": str(stop_loss),
        "take_profit_prices": [str(tp) for tp in tps],
        "amount_step": str(amount_step),
        "price_step": str(price_step),
        "min_notional": str(min_notional),
        "liability_in_order": "0",
    }

    try:
        fresh_preflight = build_main_account_preflight(**preflight_kwargs)
    except MainAccountPreflightError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    if fresh_preflight.get("ready_for_manual_review") is not True:
        raise HTTPException(
            status_code=409,
            detail=(
                fresh_preflight.get("order_book_blocker")
                or fresh_preflight.get("final_risk_blocker")
                or "main_live_preflight_not_ready"
            ),
        )

    confirmation_token = uuid4().hex
    ledger_order = None
    try:
        ledger_order, created = create_pending_main_order(
            session,
            user_id=int(user.id),
            idempotency_key=body.idempotency_key,
            client_reference="tm-" + hashlib.sha256(
                f"{user.id}:{body.idempotency_key}".encode("utf-8")
            ).hexdigest()[:32],
            market_symbol=symbol,
            timeframe=str(settings_payload["timeframes"][0]),
            direction=body.side,
            leverage=format(leverage, "f"),
            request_payload={
                "symbol": symbol,
                "side": body.side,
                "entry_price": str(entry_price),
                "stop_loss": str(stop_loss),
                "leverage": format(leverage, "f"),
                "margin_usdt": str(margin_usdt),
                "fee_rate_per_side": str(fee_rate),
                "order_book_observed_at": live_snapshot["order_book_snapshot"].get("observed_at"),
                "preflight_ready": True,
            },
            confirmation_token=confirmation_token,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=2),
        )
        if not created:
            raise MainOrderLedgerError("idempotency_request_already_exists")
        session.commit()
        ledger_order = claim_main_order_submission(
            session,
            order_id=ledger_order.id,
            user_id=int(user.id),
            confirmation_token=confirmation_token,
            manual_approval_required=policy.manual_approval_required,
            live_orders_enabled=policy.live_orders_enabled,
            execution_authorized=policy.execution_authorized,
        )
        session.commit()
    except MainOrderLedgerError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except Exception:
        session.rollback()
        logger.error("[TradingBot] Main order submission claim failed (user_id=%s)", user.id)
        raise HTTPException(status_code=500, detail="main_order_claim_failed") from None

    def _fetch_fresh_oco_market_price() -> Decimal:
        latest_book = fetch_nobitex_paper_orderbook(market_row["ticker"], depth=20)
        observed_at = latest_book.observed_at
        if not isinstance(observed_at, datetime) or observed_at.tzinfo is None:
            raise MainOcoPlanningError("oco_orderbook_timestamp_unavailable")
        age_seconds = (datetime.now(timezone.utc) - observed_at.astimezone(timezone.utc)).total_seconds()
        if age_seconds < 0 or age_seconds > 8:
            raise MainOcoPlanningError("oco_orderbook_stale")
        raw_best_bid = getattr(latest_book, "best_bid", None)
        raw_best_ask = getattr(latest_book, "best_ask", None)
        if raw_best_bid is None:
            bids = getattr(latest_book, "bids", ())
            raw_best_bid = bids[0][0] if bids else None
        if raw_best_ask is None:
            asks = getattr(latest_book, "asks", ())
            raw_best_ask = asks[0][0] if asks else None
        best_bid = Decimal(str(raw_best_bid))
        best_ask = Decimal(str(raw_best_ask))
        if (
            not best_bid.is_finite()
            or not best_ask.is_finite()
            or best_bid <= 0
            or best_ask < best_bid
        ):
            raise MainOcoPlanningError("oco_orderbook_invalid")
        raw_last_trade_price = getattr(latest_book, "last_trade_price", None)
        try:
            last_trade_price = Decimal(str(raw_last_trade_price))
        except (InvalidOperation, TypeError, ValueError):
            raise MainOcoPlanningError("oco_last_trade_price_unavailable") from None
        if not last_trade_price.is_finite() or last_trade_price <= 0:
            raise MainOcoPlanningError("oco_last_trade_price_unavailable")
        return last_trade_price

    callbacks["fetch_current_price_fn"] = _fetch_fresh_oco_market_price

    try:
        cycle = run_manual_entry_cycle(
            policy=policy,
            user_id=str(user.id),
            manual_approval_confirmed=True,
            dry_run=False,
            order_margin_usdt=body.margin_usdt,
            preflight_kwargs=preflight_kwargs,
            oco_plan_kwargs=oco_plan_kwargs,
            **callbacks,
        )
    except Exception:
        try:
            mark_main_order_submission_unknown(
                session,
                order_id=ledger_order.id,
                user_id=int(user.id),
                error_code="manual_entry_cycle_exception",
            )
            session.commit()
        except Exception:
            session.rollback()
            logger.error("[TradingBot] Main order unknown-state persistence failed (user_id=%s)", user.id)
        raise HTTPException(status_code=502, detail="main_entry_result_requires_reconciliation") from None

    try:
        if cycle.get("order_submitted") is True:
            exchange_order_id = cycle.get("exchange_order_id")
            if isinstance(exchange_order_id, bool) or not isinstance(exchange_order_id, int) or exchange_order_id <= 0:
                mark_main_order_submission_unknown(
                    session,
                    order_id=ledger_order.id,
                    user_id=int(user.id),
                    error_code="exchange_order_id_unavailable",
                )
            else:
                mark_main_order_submitted(
                    session,
                    order_id=ledger_order.id,
                    user_id=int(user.id),
                    entry_order_id=exchange_order_id,
                    response_payload={"status": "ok", "order_id": exchange_order_id},
                )
                reconciliation = cycle.get("reconciliation")
                if isinstance(reconciliation, dict) and reconciliation.get("state") in {
                    "awaiting_fill",
                    "entry_canceled_unfilled",
                    "entry_order_remainder_open",
                    "order_status_unresolved",
                    "order_timestamp_mismatch",
                    "position_not_found",
                    "position_not_yet_visible",
                    "position_match_ambiguous",
                    "position_open_unprotected",
                    "position_closed_pre_protection",
                    "position_status_unresolved",
                }:
                    record_main_order_reconciliation(
                        session,
                        order_id=ledger_order.id,
                        user_id=int(user.id),
                        reconciliation=reconciliation,
                    )
                planned_oco = cycle.get("oco_plan")
                position_id = reconciliation.get("position_id") if isinstance(reconciliation, dict) else None
                if (
                    isinstance(planned_oco, list)
                    and len(planned_oco) == 3
                    and isinstance(position_id, int)
                    and not isinstance(position_id, bool)
                    and position_id > 0
                    and reconciliation.get("state") == "position_open_unprotected"
                ):
                    total_liability = sum(
                        (Decimal(str(leg.get("amount"))) for leg in planned_oco if isinstance(leg, dict)),
                        Decimal("0"),
                    )
                    persist_main_order_oco_plan(
                        session,
                        order_id=ledger_order.id,
                        user_id=int(user.id),
                        plan={
                            "position_id": position_id,
                            "total_liability": format(total_liability, "f"),
                            "sum_of_leg_amounts": format(total_liability, "f"),
                            "legs": planned_oco,
                            "execution_authorized": False,
                            "orders_submitted": False,
                        },
                    )
                    submitted_oco = cycle.get("submitted_oco_legs")
                    if isinstance(submitted_oco, list):
                        for planned_leg, response in zip(planned_oco, submitted_oco):
                            if isinstance(planned_leg, dict) and isinstance(response, dict):
                                ledger_order, _recorded = record_main_order_oco_pair_result(
                                    session,
                                    order_id=ledger_order.id,
                                    user_id=int(user.id),
                                    target=str(
                                        planned_leg.get("target")
                                        or {"1": "TP1", "2": "TP2", "3": "TP3"}.get(
                                            str(planned_leg.get("target_index") or ""), ""
                                        )
                                    ),
                                    response=response,
                                )
                                if ledger_order.state == "reconciliation_required":
                                    break
                    if cycle.get("status") == "oco_leg_submit_halted":
                        failed_index = str(cycle.get("failed_target_index") or "1")
                        failed_target = {"1": "TP1", "2": "TP2", "3": "TP3"}.get(failed_index, "TP1")
                        logger.error(
                            "[TradingBot] Main OCO installation halted (user_id=%s order_id=%s target=%s blocker=%s)",
                            user.id,
                            ledger_order.id,
                            failed_target,
                            cycle.get("blocker"),
                        )
                        mark_main_order_oco_failure(
                            session,
                            order_id=ledger_order.id,
                            user_id=int(user.id),
                            target=failed_target,
                            blocker=str(cycle.get("blocker") or "oco_installation_halted"),
                        )
        else:
            mark_main_order_rejected(
                session,
                order_id=ledger_order.id,
                user_id=int(user.id),
                error_code=str(cycle.get("blocker") or cycle.get("status") or "entry_not_submitted"),
            )
        session.commit()
    except Exception:
        session.rollback()
        logger.exception(
            "[TradingBot] Main order ledger result persistence failed (user_id=%s)",
            user.id,
        )
        raise HTTPException(status_code=500, detail="main_order_result_persistence_failed") from None

    oco_reconciliation: dict[str, Any] | None = None
    oco_reconciliation_error: str | None = None
    if cycle.get("status") == "position_protected" and ledger_order.state == "protection_installing":
        try:
            request.state._trademun_internal_oco_reconcile = True
            try:
                oco_reconciliation = reconcile_main_order_oco(
                    ledger_order.id,
                    request,
                    user,
                    session,
                )
            finally:
                request.state._trademun_internal_oco_reconcile = False
            refreshed_order = get_user_main_order(
                session,
                order_id=ledger_order.id,
                user_id=user.id,
            )
            if refreshed_order is not None:
                ledger_order = refreshed_order
        except HTTPException as exc:
            oco_reconciliation_error = (
                str(exc.detail.get("blocker") or "main_oco_reconciliation_unavailable")
                if isinstance(exc.detail, dict)
                else "main_oco_reconciliation_unavailable"
            )
            session.rollback()
        except Exception:
            oco_reconciliation_error = "main_oco_reconciliation_unavailable"
            session.rollback()
            logger.warning(
                "[TradingBot] Immediate main OCO verification deferred (user_id=%s, order_id=%s)",
                user.id,
                ledger_order.id,
            )

    final_status = cycle.get("status")
    if cycle.get("status") == "position_protected" and ledger_order.state != "protection_active":
        final_status = "protection_reconciliation_required"

    pf = cycle.get("preflight") or {}
    preflight_summary = {
        "account_preflight_passed": pf.get("account_preflight_passed", False),
        "order_book_checked": pf.get("order_book_checked", False),
        "order_book_blocker": pf.get("order_book_blocker"),
        "final_risk_checked": pf.get("final_risk_checked", False),
        "final_risk_blocker": pf.get("final_risk_blocker"),
        "ready_for_manual_review": pf.get("ready_for_manual_review", False),
        "execution_authorized": policy.execution_authorized,
        "live_orders_enabled": policy.live_orders_enabled,
        "checks": pf.get("checks", {}),
    }

    return {
        "ok": True,
        "status": final_status,
        "preflight": preflight_summary,
        "gate": cycle.get("gate", {}),
        "order_submitted": bool(cycle.get("order_submitted", False)),
        "exchange_order_id": cycle.get("exchange_order_id"),
        "ledger_order_id": ledger_order.id,
        "ledger_state": ledger_order.state,
        "requires_manual_reconciliation": bool(
            cycle.get("requires_manual_reconciliation", False)
            or ledger_order.state in {
                "submitted",
                "submission_unknown",
                "entry_order_remainder_open",
                "position_open_unprotected",
                "position_closed_pre_protection",
                "protection_planned",
                "protection_installing",
                "reconciliation_required",
            }
        ),
        "place_protective_oco": bool(cycle.get("place_protective_oco", False)),
        "reconciliation": cycle.get("reconciliation"),
        "oco_reconciliation": oco_reconciliation,
        "oco_reconciliation_error": oco_reconciliation_error,
        "submitted_oco_legs": cycle.get("submitted_oco_legs", []),
        "audit_events": cycle.get("audit_events", []),
        "mode": "semi_auto",
        "manual_approval_required": True,
        "withdrawals_enabled": False,
        "execution_authorized": policy.execution_authorized,
        "live_orders_enabled": policy.live_orders_enabled,
    }


class MainManualClosePositionRequest(BaseModel):
    position_id: int = Field(gt=0)
    symbol: str | None = None
    amount: str | None = Field(default=None, min_length=1, max_length=64)
    price: str | None = Field(default=None, min_length=1, max_length=64)
    manual_approval_confirmed: bool = False


def _fresh_external_position_close_quote(
    *,
    client: Any,
    session: Session,
    user_id: int,
    position_id: int,
) -> dict[str, Any]:
    """Build a short-lived, read-only full-close quote from Nobitex position and order book."""
    from services.trading_bot_paper_orderbook import fetch_nobitex_paper_orderbook

    try:
        payload = client.list_positions(status="active")
    except Exception:
        raise HTTPException(status_code=502, detail="main_position_snapshot_unavailable") from None
    if not isinstance(payload, dict) or payload.get("status") != "ok":
        raise HTTPException(status_code=409, detail="main_position_snapshot_invalid")
    if payload.get("hasNext") is True:
        raise HTTPException(status_code=409, detail="main_position_snapshot_incomplete")
    rows = payload.get("positions")
    if not isinstance(rows, list):
        raise HTTPException(status_code=409, detail="main_position_snapshot_invalid")
    position = next(
        (
            item for item in rows
            if isinstance(item, dict)
            and str(item.get("id") or "") == str(position_id)
            and str(item.get("status") or "").strip().lower() in {"open", "active"}
        ),
        None,
    )
    if position is None:
        raise HTTPException(status_code=409, detail="main_position_not_open")

    src_currency = str(position.get("srcCurrency") or "").strip().upper()
    dst_currency = str(position.get("dstCurrency") or "").strip().upper()
    symbol = f"{src_currency}{dst_currency}"
    if not src_currency or dst_currency != "USDT":
        raise HTTPException(status_code=409, detail="main_position_close_market_unsupported")
    raw_side = str(position.get("side") or "").strip().lower()
    if raw_side in {"short", "sell"}:
        close_side = "buy"
    elif raw_side in {"long", "buy"}:
        close_side = "sell"
    else:
        raise HTTPException(status_code=409, detail="main_position_side_unavailable")

    try:
        liability_raw = position.get("liability")
        if liability_raw is None:
            liability_raw = position.get("remainingAmount") or position.get("delegatedAmount")
        liability = Decimal(str(liability_raw))
        liability_in_order = Decimal(str(position.get("liabilityInOrder") or "0"))
        asset_in_order = Decimal(str(position.get("assetInOrder") or "0"))
        if (
            not liability.is_finite()
            or liability <= 0
            or not liability_in_order.is_finite()
            or liability_in_order < 0
            or not asset_in_order.is_finite()
            or asset_in_order < 0
        ):
            raise InvalidOperation
    except (InvalidOperation, TypeError, ValueError):
        raise HTTPException(status_code=409, detail="main_position_amount_unverified") from None

    # Existing exchange orders may already reserve part of the position. Do not
    # submit a second close against an ambiguous/partially reserved liability.
    if liability_in_order > 0 or asset_in_order > 0:
        raise HTTPException(status_code=409, detail="main_position_close_has_open_orders")
    try:
        amount = round_quantity_down(liability, MARGIN_POSITION_CLOSE_AMOUNT_STEP)
    except NobitexMarketRulesError:
        raise HTTPException(status_code=409, detail="main_position_close_amount_invalid") from None

    try:
        catalog = _fresh_main_margin_market_catalog(session, user_id)
        markets = available_nobitex_margin_symbols(catalog)
        market = next(
            (item for item in markets if isinstance(item, dict) and str(item.get("symbol") or "").upper() == symbol),
            None,
        )
        if market is None or not isinstance(market.get("ticker"), str) or not market["ticker"]:
            raise HTTPException(status_code=409, detail="main_position_close_market_unsupported")
        with requests.Session() as market_rules_session:
            market_rules = fetch_public_market_rules(
                session=market_rules_session,
                symbol=symbol,
                force_refresh=True,
            )
        if market_rules.price_step is None:
            raise HTTPException(status_code=409, detail="main_position_close_price_precision_unavailable")
        book = fetch_nobitex_paper_orderbook(market["ticker"], depth=20)
    except HTTPException:
        raise
    except (TradingBotCredentialError, CredentialEncryptionError, NobitexApiKeyError) as exc:
        _raise_credential_error(exc)
    except (NobitexMarketDataError, OpportunityPreferencesError, NobitexMarketRulesError, PaperOrderBookError, ValueError, TypeError):
        raise HTTPException(status_code=503, detail="main_position_close_market_data_unavailable") from None
    except Exception:
        logger.error("[TradingBot] External position close quote failed (user_id=%s, position_id=%s)", user_id, position_id)
        raise HTTPException(status_code=502, detail="main_position_close_quote_unavailable") from None

    age_seconds = (datetime.now(timezone.utc) - book.observed_at).total_seconds()
    if age_seconds < 0 or age_seconds > 8:
        raise HTTPException(status_code=409, detail="main_position_close_quote_stale")
    levels = book.asks if close_side == "buy" else book.bids
    price = book.best_ask if close_side == "buy" else book.best_bid
    if not levels or levels[0][0] != price or levels[0][1] < amount:
        raise HTTPException(status_code=409, detail="main_position_close_depth_insufficient")
    try:
        rounded_price = round_price_to_step(
            price,
            market_rules.price_step,
            direction="up" if close_side == "buy" else "down",
        )
    except NobitexMarketRulesError:
        raise HTTPException(status_code=409, detail="main_position_close_price_invalid") from None
    if rounded_price != price:
        raise HTTPException(status_code=409, detail="main_position_close_price_precision_changed")

    return {
        "position": position,
        "symbol": symbol,
        "side": raw_side,
        "close_side": close_side,
        "amount": format(amount, "f"),
        "price": format(price, "f"),
        "orderbook_observed_at": book.observed_at.isoformat(),
        "orderbook_age_ms": int(age_seconds * 1000),
        "depth_quantity_at_price": format(levels[0][1], "f"),
        "unrealized_pnl": position.get("unrealizedPNL"),
        "unrealized_pnl_percent": position.get("unrealizedPNLPercent"),
        "extension_fee": position.get("extensionFee"),
    }


@router.get("/main/positions/{position_id}/close-preview")
def preview_main_external_position_close(
    position_id: int,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Return a short-lived order-book price for a manually confirmed external-position close."""
    rate_limit_for(request, "trading_bot_main_close_preview_ip", limit=8, window_sec=60)
    rate_limit_user(request, "trading_bot_main_close_preview_user", user.id, limit=4, window_sec=60)
    client = _load_user_nobitex_client_for_main(user.id)
    permissions = {str(item).strip().upper() for item in getattr(client, "_granted_permissions", ())}
    if "WITHDRAW" in permissions:
        raise HTTPException(status_code=403, detail={"blocker": "nobitex_api_key_withdraw_permission_forbidden"})
    if "READ" not in permissions:
        raise HTTPException(status_code=403, detail="read_permission_required")
    quote = _fresh_external_position_close_quote(
        client=client,
        session=session,
        user_id=int(user.id),
        position_id=position_id,
    )
    return {
        "ok": True,
        "quote": {
            "position_id": position_id,
            "symbol": quote["symbol"],
            "side": quote["side"],
            "close_side": quote["close_side"],
            "amount": quote["amount"],
            "price": quote["price"],
            "orderbook_observed_at": quote["orderbook_observed_at"],
            "orderbook_age_ms": quote["orderbook_age_ms"],
            "depth_quantity_at_price": quote["depth_quantity_at_price"],
            "unrealized_pnl": quote["unrealized_pnl"],
            "unrealized_pnl_percent": quote["unrealized_pnl_percent"],
            "extension_fee": quote["extension_fee"],
            "full_close": True,
            "price_source": "nobitex_orderbook_best_bid_ask",
        },
        "execution_authorized": False,
        "live_order_submitted": False,
    }


@router.post("/main/close-position")
def close_main_position_manually(
    body: MainManualClosePositionRequest,
    request: Request,
    user: User = Depends(get_current_user_detached),
    session: Session = Depends(get_session),
) -> dict[str, Any]:
    """Submit one manually confirmed close at the exact fresh opposing best order-book price."""
    from services.trading_bot_main_audit_log import build_main_audit_event
    from services.trading_bot_main_orchestrator import (
        AMBIGUOUS_ERROR_CODES,
        load_main_manual_gate_policy_from_env,
    )

    rate_limit_for(request, "trading_bot_main_close_submit_ip", limit=30, window_sec=60)
    rate_limit_user(request, "trading_bot_main_close_submit_user", user.id, limit=20, window_sec=60)
    policy = load_main_manual_gate_policy_from_env()
    if not policy.execution_authorized or not policy.live_orders_enabled:
        raise HTTPException(
            status_code=403,
            detail={
                "blocker": "execution_not_authorized",
                "execution_authorized": False,
                "live_orders_enabled": False,
            },
        )
    if not body.manual_approval_confirmed:
        raise HTTPException(
            status_code=403,
            detail={
                "blocker": "manual_approval_not_confirmed",
                "execution_authorized": policy.execution_authorized,
                "live_orders_enabled": policy.live_orders_enabled,
            },
        )

    client = _load_user_nobitex_client_for_main(user.id)
    permissions = {str(item).strip().upper() for item in getattr(client, "_granted_permissions", ())}
    if "WITHDRAW" in permissions:
        raise HTTPException(
            status_code=403,
            detail={
                "blocker": "nobitex_api_key_withdraw_permission_forbidden",
                "execution_authorized": False,
                "live_orders_enabled": False,
            },
        )
    if "READ" not in permissions:
        raise HTTPException(status_code=403, detail="read_permission_required")
    if "TRADE" not in permissions:
        raise HTTPException(status_code=403, detail={"blocker": "nobitex_api_key_trade_permission_required"})
    quote = _fresh_external_position_close_quote(
        client=client,
        session=session,
        user_id=int(user.id),
        position_id=body.position_id,
    )
    if body.symbol and body.symbol.strip().upper() != quote["symbol"]:
        raise HTTPException(status_code=409, detail="main_position_symbol_mismatch")
    try:
        requested_amount = Decimal(str(body.amount))
        requested_price = Decimal(str(body.price))
        quoted_amount = Decimal(quote["amount"])
        quoted_price = Decimal(quote["price"])
    except (InvalidOperation, TypeError, ValueError):
        raise HTTPException(status_code=409, detail="main_position_close_preview_required") from None
    if (
        not requested_amount.is_finite()
        or not requested_price.is_finite()
        or requested_amount != quoted_amount
        or requested_price != quoted_price
    ):
        raise HTTPException(status_code=409, detail="main_position_close_quote_changed")

    # Bot-owned positions may have six live OCO orders reserving their quantity.
    # Never submit a manual close until those protections have been reconciled.
    bot_order = session.exec(
        select(TradingBotMainOrder)
        .where(
            TradingBotMainOrder.user_id == int(user.id),
            TradingBotMainOrder.position_id == int(body.position_id),
            TradingBotMainOrder.state.in_({
                "protection_planned",
                "protection_installing",
                "protection_active",
                "reconciliation_required",
            }),
        )
        .order_by(TradingBotMainOrder.updated_at.desc(), TradingBotMainOrder.id.desc())
        .limit(1)
    ).first()
    if bot_order is not None:
        raise HTTPException(
            status_code=409,
            detail={
                "blocker": "main_bot_oco_protection_must_be_reconciled_before_manual_close",
                "ledger_order_id": int(bot_order.id),
                "order_state": str(bot_order.state),
                "execution_authorized": policy.execution_authorized,
                "live_order_submitted": False,
            },
        )

    audit_events: list[dict[str, Any]] = []
    try:
        exchange_resp = client.close_position(
            body.position_id,
            amount=quote["amount"],
            price=quote["price"],
        )
        if not isinstance(exchange_resp, dict) or str(exchange_resp.get("status") or "").lower() not in {"ok", "success"}:
            raise RuntimeError("exchange_close_response_unconfirmed")
    except Exception as exc:
        code = str(exc).strip() or exc.__class__.__name__
        is_ambiguous = isinstance(exc, TimeoutError) or code in AMBIGUOUS_ERROR_CODES
        audit_events.append(
            build_main_audit_event(
                event_type="manual_external_position_close_halted",
                user_id=str(user.id),
                symbol=quote["symbol"],
                status="close_position_halted",
                blocker=code,
                metadata={"position_id": body.position_id, "requires_manual_reconciliation": is_ambiguous},
            )
        )
        raise HTTPException(
            status_code=502,
            detail={
                "blocker": code,
                "requires_manual_reconciliation": is_ambiguous,
                "audit_events": audit_events,
            },
        ) from None

    audit_events.append(
        build_main_audit_event(
            event_type="manual_external_position_close_submitted",
            user_id=str(user.id),
            symbol=quote["symbol"],
            status="close_position_submitted",
            metadata={
                "position_id": body.position_id,
                "amount": quote["amount"],
                "price": quote["price"],
                "orderbook_observed_at": quote["orderbook_observed_at"],
            },
        )
    )
    return {
        "ok": True,
        "status": "close_position_submitted",
        "position_id": body.position_id,
        "symbol": quote["symbol"],
        "amount": quote["amount"],
        "price": quote["price"],
        "exchange_response": exchange_resp,
        "audit_events": audit_events,
        "mode": "semi_auto",
        "manual_approval_required": True,
        "withdrawals_enabled": False,
        "execution_authorized": policy.execution_authorized,
        "live_orders_enabled": policy.live_orders_enabled,
    }


class MainSuperviseBreakevenRequest(BaseModel):
    symbol: str
    side: Literal["long", "short"]
    position_id: int = Field(gt=0)
    entry_price: str
    current_stop_price: str
    price_step: str
    move_stop_to_breakeven_after_tp1: bool = True
    tp1_filled: bool = False
    position_snapshot: dict[str, Any] | None = None
    fee_rate_per_side: str = "0.0013"
    already_moved_to_breakeven: bool = False
    execute: bool = False
    manual_approval_confirmed: bool = False


@router.post("/main/supervise-breakeven")
def supervise_main_breakeven_endpoint(
    body: MainSuperviseBreakevenRequest,
    user: User = Depends(get_current_user_detached),
) -> dict[str, Any]:
    """Plan or execute a fee-aware TP1->Breakeven stop move with fail-closed guards."""
    from services.trading_bot_main_orchestrator import load_main_manual_gate_policy_from_env
    from services.trading_bot_main_supervisor import (
        MainSupervisorError,
        supervise_main_position_tp1_breakeven,
    )

    policy = load_main_manual_gate_policy_from_env()
    replace_stop_fn = None

    if body.execute:
        if not policy.execution_authorized or not policy.live_orders_enabled:
            raise HTTPException(
                status_code=403,
                detail={
                    "blocker": "execution_not_authorized",
                    "execution_authorized": False,
                    "live_orders_enabled": False,
                },
            )
        if not body.manual_approval_confirmed:
            raise HTTPException(
                status_code=403,
                detail={
                    "blocker": "manual_approval_not_confirmed",
                    "execution_authorized": policy.execution_authorized,
                    "live_orders_enabled": policy.live_orders_enabled,
                },
            )
        raise HTTPException(
            status_code=409,
            detail={
                "blocker": "main_breakeven_exchange_reconciliation_required",
                "execution_authorized": policy.execution_authorized,
                "live_orders_enabled": policy.live_orders_enabled,
                "live_order_submitted": False,
            },
        )

    try:
        result = supervise_main_position_tp1_breakeven(
            user_id=str(user.id),
            symbol=body.symbol,
            side=body.side,
            position_id=body.position_id,
            entry_price=body.entry_price,
            current_stop_price=body.current_stop_price,
            price_step=body.price_step,
            move_stop_to_breakeven_after_tp1=body.move_stop_to_breakeven_after_tp1,
            tp1_filled=body.tp1_filled,
            position_snapshot=body.position_snapshot,
            fee_rate_per_side=body.fee_rate_per_side,
            already_moved_to_breakeven=body.already_moved_to_breakeven,
            replace_stop_fn=replace_stop_fn,
        )
    except MainSupervisorError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None

    return {
        "ok": True,
        **result,
        "execution_authorized": policy.execution_authorized,
        "live_orders_enabled": policy.live_orders_enabled,
    }
    

def _normalize_nobitex_open_order(row: Any) -> dict[str, Any]:
    if not isinstance(row, dict):
        return {}
    src = str(row.get("srcCurrency") or "").strip().upper()
    dst = str(row.get("dstCurrency") or "").strip().upper()
    symbol = f"{src}{dst}" if src and dst else str(row.get("market") or "").strip().upper()
    return {
        "order_id": row.get("id") or row.get("order_id"),
        "symbol": symbol,
        "side": str(row.get("type") or row.get("side") or "").strip().lower(),
        "type": str(row.get("execution") or row.get("order_type") or "limit").strip().lower(),
        "price": str(row.get("price") or ""),
        "amount": str(row.get("amount") or ""),
        "matched_amount": str(row.get("matchedAmount") or row.get("matched_amount") or "0"),
        "status": str(row.get("status") or "").strip().lower(),
        "created_at": row.get("created_at") or row.get("createdAt"),
    }


def _first_non_empty(mapping: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = mapping.get(key)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    return ""


def _normalize_nobitex_past_position(row: Any) -> dict[str, Any]:
    if not isinstance(row, dict):
        return {}
    src = str(row.get("srcCurrency") or "").strip().upper()
    dst = str(row.get("dstCurrency") or "").strip().upper()
    symbol = f"{src}{dst}" if src and dst else str(row.get("market") or "").strip().upper()
    side = str(row.get("side") or "").strip().lower()
    entry_price = _first_non_empty(row, "entryPrice", "entry_price", "openPrice", "open_price", "averagePrice", "average_price")
    exit_price = _first_non_empty(row, "exitPrice", "exit_price", "closePrice", "close_price", "settlementPrice", "settlement_price", "markPrice", "mark_price")
    amount = _first_non_empty(row, "filledAmount", "matchedAmount", "size", "quantity", "totalAmount", "liability", "amount", "totalVolume", "total_volume", "volume", "orderAmount", "order_amount")
    realized_pnl = _first_non_empty(row, "realizedPnl", "realized_pnl", "netProfit", "net_profit", "profit", "totalProfit", "pnl", "gain", "totalGain", "total_gain")
    leverage = _first_non_empty(row, "leverage") or "1"
    collateral = _first_non_empty(row, "collateral", "margin")
    is_estimated_pnl = False
    if realized_pnl == "" and entry_price != "" and exit_price != "":
        try:
            entry_dec = Decimal(entry_price)
            exit_dec = Decimal(exit_price)
            amount_dec: Decimal | None = None
            if amount != "":
                amount_dec = Decimal(amount)
            elif collateral != "" and leverage != "" and entry_dec > Decimal("0"):
                amount_dec = (Decimal(collateral) * Decimal(leverage)) / entry_dec
            if amount_dec is not None and amount_dec > Decimal("0") and entry_dec > Decimal("0") and exit_dec > Decimal("0"):
                if side in {"buy", "long"}:
                    est = (exit_dec - entry_dec) * amount_dec
                elif side in {"sell", "short"}:
                    est = (entry_dec - exit_dec) * amount_dec
                else:
                    est = None
                if est is not None:
                    realized_pnl = format(est.quantize(Decimal("0.0001")), "f").rstrip("0").rstrip(".") or "0"
                    is_estimated_pnl = True
        except (InvalidOperation, ValueError, TypeError):
            pass
    return {
        "position_id": row.get("id") or row.get("position_id"),
        "symbol": symbol,
        "side": side,
        "leverage": leverage,
        "entry_price": entry_price,
        "exit_price": exit_price,
        "amount": amount,
        "collateral": collateral,
        "realized_pnl": realized_pnl,
        "is_estimated_pnl": is_estimated_pnl,
        "status": str(row.get("status") or "").strip().lower(),
        "opened_at": row.get("openedAt") or row.get("opened_at") or row.get("createdAt") or row.get("created_at"),
        "closed_at": row.get("closedAt") or row.get("closed_at") or row.get("createdAt"),
    }


@router.get("/main/open-orders")
def get_main_open_orders(
    user: User = Depends(get_current_user_detached),
) -> dict[str, Any]:
    """Return read-only open Nobitex margin orders with safe fields only."""
    try:
        client = _load_user_nobitex_client_for_main(user.id)
    except HTTPException as exc:
        if exc.status_code == 409:
            return {"ok": True, "connected": False, "orders": []}
        raise
    try:
        resp = client.list_orders(status="open", trade_type="margin")
    except Exception:
        return {"ok": True, "connected": True, "orders": [], "unavailable": True}
    raw_orders = resp.get("orders") if isinstance(resp, dict) else []
    orders = [
        mapped
        for item in (raw_orders if isinstance(raw_orders, list) else [])
        if (mapped := _normalize_nobitex_open_order(item))
    ]
    return {"ok": True, "connected": True, "orders": orders}


@router.get("/main/trade-history")
def get_main_trade_history(
    user: User = Depends(get_current_user_detached),
) -> dict[str, Any]:
    """Return read-only completed Nobitex margin positions with safe fields only."""
    try:
        client = _load_user_nobitex_client_for_main(user.id)
    except HTTPException as exc:
        if exc.status_code == 409:
            return {"ok": True, "connected": False, "trades": []}
        raise
    try:
        resp = client.list_positions(status="past", dst_currency="usdt")
    except Exception:
        return {"ok": True, "connected": True, "trades": [], "unavailable": True}
    raw_positions = resp.get("positions") if isinstance(resp, dict) else []
    trades = [
        mapped
        for item in (raw_positions if isinstance(raw_positions, list) else [])
        if (mapped := _normalize_nobitex_past_position(item))
    ]
    return {"ok": True, "connected": True, "trades": trades}

