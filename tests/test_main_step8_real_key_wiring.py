from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from api.deps import get_current_user_detached
from api.database import get_session
from api.routers import trading_bot as trading_bot_router
from services import trading_bot_main_order_ledger, trading_bot_main_snapshot_adapter, trading_bot_paper_orderbook
from api.routers.trading_bot import (
    MainManualEntryRequest,
    _resolve_main_execution_callbacks,
    require_bot_subscription,
    router,
)


class _FakeSession:
    def exec(self, *_args, **_kwargs):
        return SimpleNamespace(first=lambda: SimpleNamespace(settings_json="{}"))

    def commit(self):
        return None

    def rollback(self):
        return None


def _build_app() -> FastAPI:
    app = FastAPI()
    app.include_router(router)
    fake_user = SimpleNamespace(id=1, is_admin=True)
    app.dependency_overrides[get_current_user_detached] = lambda: fake_user
    app.dependency_overrides[require_bot_subscription] = lambda: fake_user
    app.dependency_overrides[get_session] = lambda: _FakeSession()
    return app


def _valid_payload(
    *,
    order_book_snapshot: dict | None = None,
    manual_approval_confirmed: bool = False,
    use_live_read_only_snapshot: bool = False,
) -> dict:
    if order_book_snapshot is None:
        order_book_snapshot = {
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "best_bid": "49995",
            "best_ask": "50005",
            "top_liquidity_usdt": "10000",
        }
    payload = {
        "symbol": "BTCUSDT",
        "side": "long",
        "entry_price": 50000,
        "stop_loss": 49000,
        "leverage": 2,
        "margin_usdt": 100,
        "min_notional": 5,
        "manual_approval_confirmed": manual_approval_confirmed,
        "use_live_read_only_snapshot": use_live_read_only_snapshot,
        "order_book_snapshot": order_book_snapshot,
        "account_snapshot": {"settings": {"allocation_usdt": "1000"}},
    }
    if manual_approval_confirmed:
        payload["idempotency_key"] = "main-step8-test-key-0001"
    return payload


def _missing_key_exc() -> HTTPException:
    return HTTPException(
        status_code=409,
        detail={
            "blocker": "nobitex_api_key_not_configured",
            "execution_authorized": False,
            "live_orders_enabled": False,
        },
    )


def _patch_live_context(monkeypatch: pytest.MonkeyPatch, snapshot: dict) -> None:
    now = datetime.now(timezone.utc)
    monkeypatch.setattr(
        trading_bot_router,
        "normalize_main_trading_settings",
        lambda *_args, **_kwargs: {
            "symbols": ["BTCUSDT"],
            "timeframes": ["5m"],
            "direction": "both",
            "max_leverage": "3",
            "allocation_usdt": "2000",
            "max_margin_per_trade_usdt": "100",
            "max_concurrent_positions": 2,
            "max_daily_trades": 10,
            "risk_per_trade_pct": "1",
            "max_daily_loss_pct": "3",
            "fee_rate": "0.0013",
            "slippage_rate": "0.0005",
        },
    )
    monkeypatch.setattr(trading_bot_router, "_fresh_main_margin_market_catalog", lambda *_args, **_kwargs: {})
    monkeypatch.setattr(
        trading_bot_router,
        "available_nobitex_margin_symbols",
        lambda _catalog: [{
            "symbol": "BTCUSDT",
            "ticker": "BTC",
            "market_active": True,
            "pool_status": "active",
            "buy_enabled": True,
            "sell_enabled": True,
            "max_leverage": "10",
        }],
    )
    monkeypatch.setattr(
        trading_bot_router,
        "fetch_public_market_rules",
        lambda **_kwargs: SimpleNamespace(
            amount_step=Decimal("0.0001"),
            price_step=Decimal("0.01"),
            min_notional=None,
        ),
    )
    monkeypatch.setattr(
        trading_bot_paper_orderbook,
        "fetch_nobitex_paper_orderbook",
        lambda *_args, **_kwargs: SimpleNamespace(
            bids=((Decimal("49995"), Decimal("1")),),
            asks=((Decimal("50005"), Decimal("1")),),
            observed_at=now,
            last_trade_price=Decimal("50000"),
        ),
    )
    monkeypatch.setattr(
        trading_bot_main_snapshot_adapter,
        "fetch_live_read_only_dry_run_snapshots",
        lambda *_args, **_kwargs: snapshot,
    )


def test_resolve_callbacks_missing_key_raises_409(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", "true")
    monkeypatch.setattr(trading_bot_router, "has_unresolved_user_main_orders", lambda *_args, **_kwargs: False)

    def _raise_missing(_user_id):
        raise _missing_key_exc()

    monkeypatch.setattr(trading_bot_router, "_load_user_nobitex_client_for_main", _raise_missing)

    client = TestClient(_build_app())
    payload = _valid_payload(manual_approval_confirmed=True)
    resp = client.post("/trading-bot/main/manual-entry", json=payload)

    assert resp.status_code == 409
    assert resp.json()["detail"]["blocker"] == "nobitex_api_key_not_configured"


def test_resolve_callbacks_withdraw_permission_rejected_403() -> None:
    user = SimpleNamespace(id="user-1", is_admin=True)
    body = MainManualEntryRequest(**_valid_payload(manual_approval_confirmed=True))
    mock_client = SimpleNamespace(_granted_permissions=frozenset({"READ", "TRADE", "WITHDRAW"}))

    with pytest.raises(HTTPException) as exc_info:
        _resolve_main_execution_callbacks(
            user=user,
            body=body,
            client_loader=lambda _user_id: mock_client,
        )

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail["blocker"] == "nobitex_api_key_withdraw_permission_forbidden"


def test_resolve_callbacks_missing_trade_permission_rejected_403() -> None:
    user = SimpleNamespace(id="user-1", is_admin=True)
    body = MainManualEntryRequest(**_valid_payload(manual_approval_confirmed=True))
    mock_client = SimpleNamespace(_granted_permissions=frozenset({"READ"}))

    with pytest.raises(HTTPException) as exc_info:
        _resolve_main_execution_callbacks(
            user=user,
            body=body,
            client_loader=lambda _user_id: mock_client,
        )

    assert exc_info.value.status_code == 403
    assert exc_info.value.detail["blocker"] == "nobitex_api_key_trade_permission_required"


def test_manual_entry_with_valid_trade_only_key_executes_and_redacts_audit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", "true")
    monkeypatch.setattr(trading_bot_router, "has_unresolved_user_main_orders", lambda *_args, **_kwargs: False)
    now = datetime.now(timezone.utc)
    secret_token = "SUPER_SECRET_NOBITEX_KEY_999"

    class _FakeTradeOnlyClient:
        _granted_permissions = frozenset({"READ", "TRADE"})
        api_key = secret_token

        def __init__(self) -> None:
            self.margin_orders: list[dict] = []
            self.oco_calls: list[dict] = []
            self.reserved_liability = Decimal("0")

        def add_margin_order(self, **kwargs):
            self.margin_orders.append(kwargs)
            return {"status": "ok", "order": {"id": 7001}}

        def get_order_by_id(self, order_id, *, src_currency=None, dst_currency=None):
            del src_currency, dst_currency
            return {
                "id": order_id,
                "tradeType": "Margin",
                "type": "buy",
                "side": "open",
                "status": "Done",
                "srcCurrency": "Bitcoin",
                "dstCurrency": "Tether",
                "amount": "0.00400000",
                "matchedAmount": "0.00400000",
                "leverage": "2",
                "created_at": (now + timedelta(milliseconds=500)).isoformat(),
            }

        def list_positions(self, *, status="active", **_kwargs):
            assert status == "active"
            return {
                "status": "ok",
                "hasNext": False,
                "positions": [
                    {
                        "id": 9901,
                        "srcCurrency": "btc",
                        "dstCurrency": "usdt",
                        "side": "buy",
                        "status": "Open",
                        "leverage": "2",
                        "createdAt": (now + timedelta(milliseconds=600)).isoformat(),
                        "openedAt": (now + timedelta(seconds=2)).isoformat(),
                        "delegatedAmount": "0.004",
                        "liability": "0.004",
                        "liabilityInOrder": format(self.reserved_liability, "f"),
                        "assetInOrder": "0",
                        "totalAsset": "250",
                    }
                ],
            }

        def close_position(self, **kwargs):
            index = len(self.oco_calls)
            self.oco_calls.append(kwargs)
            amount = str(kwargs["amount"])
            price = str(kwargs["price"])
            stop_price = str(kwargs["stop_price"])
            stop_limit_price = str(kwargs["stop_limit_price"])
            self.reserved_liability += Decimal(amount)
            take_profit_id = 8100 + index * 2
            stop_loss_id = take_profit_id + 1
            return {
                "status": "ok",
                "orders": [
                    {
                        "id": take_profit_id,
                        "pairId": stop_loss_id,
                        "type": "sell",
                        "execution": "Limit",
                        "status": "Active",
                        "amount": amount,
                        "price": price,
                    },
                    {
                        "id": stop_loss_id,
                        "pairId": take_profit_id,
                        "type": "sell",
                        "execution": "StopLimit",
                        "status": "Active",
                        "amount": amount,
                        "price": stop_limit_price,
                        "param1": stop_price,
                    },
                ],
            }

    fake_client = _FakeTradeOnlyClient()
    monkeypatch.setattr(
        trading_bot_router,
        "_load_user_nobitex_client_for_main",
        lambda _user_id: fake_client,
    )
    now_snapshot = datetime.now(timezone.utc)
    _patch_live_context(monkeypatch, {
        "margin_wallet_payload": {"status": "ok", "wallets": [{"currency": "usdt", "activeBalance": "250"}]},
        "positions_payload": {"status": "ok", "hasNext": False, "positions": []},
        "past_positions_payload": {"status": "ok", "hasNext": False, "positions": []},
        "delegation_payload": {"status": "ok", "limits": {"buy": [{"leverage": "2", "limit": "500"}]}},
        "open_margin_orders": 0,
        "order_book_snapshot": {
            "observed_at": now_snapshot.isoformat(),
            "best_bid": "49995",
            "best_ask": "50005",
            "best_bid_qty": "1",
            "best_ask_qty": "1",
            "top_liquidity_usdt": "49995",
        },
    })
    ledger_order = SimpleNamespace(id=123, state="awaiting_confirmation")
    monkeypatch.setattr(trading_bot_main_order_ledger, "create_pending_main_order", lambda *_args, **_kwargs: (ledger_order, True))
    monkeypatch.setattr(trading_bot_main_order_ledger, "claim_main_order_submission", lambda *_args, **_kwargs: (setattr(ledger_order, "state", "submitting") or ledger_order))
    monkeypatch.setattr(trading_bot_main_order_ledger, "mark_main_order_submitted", lambda *_args, **_kwargs: (setattr(ledger_order, "state", "submitted") or ledger_order))
    recorded_oco_targets: list[str] = []

    def _record_position_reconciliation(*_args, **_kwargs):
        ledger_order.state = "position_open_unprotected"
        return ledger_order

    def _persist_oco_plan(*_args, **_kwargs):
        ledger_order.state = "protection_planned"
        return ledger_order, True

    def _record_oco_pair(*_args, **kwargs):
        recorded_oco_targets.append(kwargs["target"])
        ledger_order.state = "protection_installing"
        return ledger_order, True

    def _reconcile_oco(*_args, **_kwargs):
        ledger_order.state = "protection_active"
        return {"ok": True, "state": "protection_active", "position_verification": {"verified": True}}

    monkeypatch.setattr(trading_bot_router, "record_main_order_reconciliation", _record_position_reconciliation)
    monkeypatch.setattr(trading_bot_router, "persist_main_order_oco_plan", _persist_oco_plan)
    monkeypatch.setattr(trading_bot_router, "record_main_order_oco_pair_result", _record_oco_pair)
    monkeypatch.setattr(trading_bot_router, "reconcile_main_order_oco", _reconcile_oco)
    monkeypatch.setattr(trading_bot_router, "get_user_main_order", lambda *_args, **_kwargs: ledger_order)

    client = TestClient(_build_app())
    payload = _valid_payload(manual_approval_confirmed=True)
    resp = client.post("/trading-bot/main/manual-entry", json=payload)

    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["order_submitted"] is True
    assert data["mode"] == "semi_auto"
    assert data["manual_approval_required"] is True
    assert data["withdrawals_enabled"] is False
    assert len(fake_client.margin_orders) == 1
    assert len(fake_client.oco_calls) == 3
    assert all(call["position_id"] == 9901 for call in fake_client.oco_calls)
    assert recorded_oco_targets == ["TP1", "TP2", "TP3"]
    assert data["status"] == "position_protected"
    assert data["ledger_state"] == "protection_active"
    assert data["requires_manual_reconciliation"] is False
    assert data["oco_reconciliation"]["position_verification"]["verified"] is True

    audit_blob = json.dumps(data["audit_events"])
    assert secret_token not in audit_blob
    assert "api_key" not in audit_blob.lower()
    assert "secret" not in audit_blob.lower()
    assert "authorization" not in audit_blob.lower()


def test_manual_entry_blocks_when_previous_main_order_is_unresolved(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", "true")
    monkeypatch.setattr(trading_bot_router, "is_main_new_entries_paused", lambda: False)
    monkeypatch.setattr(
        trading_bot_router,
        "has_unresolved_user_main_orders",
        lambda *_args, **_kwargs: True,
    )
    monkeypatch.setattr(
        trading_bot_router,
        "_load_user_nobitex_client_for_main",
        lambda *_args, **_kwargs: pytest.fail("must block before loading exchange client"),
    )
    client = TestClient(_build_app())
    payload = _valid_payload(manual_approval_confirmed=True)

    resp = client.post("/trading-bot/main/manual-entry", json=payload)

    assert resp.status_code == 409
    assert resp.json()["detail"]["blocker"] == "main_order_reconciliation_required"


def test_dry_run_preview_with_live_read_only_snapshot_returns_dry_run_ready(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class _FakeReadOnlyClient:
        _granted_permissions = frozenset({"READ"})

        def list_wallets(self, wallet_type: str):
            assert wallet_type == "margin"
            return {
                "status": "ok",
                "wallets": [{"currency": "usdt", "activeBalance": "5000"}],
            }

        def list_positions(self, *, status: str, dst_currency: str | None = None):
            del status, dst_currency
            return {"status": "ok", "hasNext": False, "positions": []}

        def get_delegation_limit(self, symbol: str):
            assert symbol == "BTCUSDT"
            return {
                "status": "ok",
                "limits": {
                    "buy": [{"leverage": "2", "limit": "10000"}],
                    "sell": [{"leverage": "2", "limit": "10000"}],
                },
            }

        def get_open_order_count(self, order_type: str):
            assert order_type == "margin"
            return 0

        def add_margin_order(self, *args, **kwargs):
            raise AssertionError("Write method add_margin_order must never be called in dry-run")

        def close_position(self, *args, **kwargs):
            raise AssertionError("Write method close_position must never be called in dry-run")

        def cancel_order(self, *args, **kwargs):
            raise AssertionError("Write method cancel_order must never be called in dry-run")

    monkeypatch.setattr(
        trading_bot_router,
        "_load_user_nobitex_client_for_main",
        lambda _user_id: _FakeReadOnlyClient(),
    )
    now_snapshot = datetime.now(timezone.utc)
    _patch_live_context(monkeypatch, {
        "margin_wallet_payload": {"status": "ok", "wallets": [{"currency": "usdt", "activeBalance": "5000"}]},
        "positions_payload": {"status": "ok", "hasNext": False, "positions": []},
        "past_positions_payload": {"status": "ok", "hasNext": False, "positions": []},
        "delegation_payload": {"status": "ok", "limits": {
            "buy": [{"leverage": "2", "limit": "10000"}],
            "sell": [{"leverage": "2", "limit": "10000"}],
        }},
        "open_margin_orders": 0,
        "order_book_snapshot": {
            "observed_at": now_snapshot.isoformat(),
            "best_bid": "49995",
            "best_ask": "50005",
            "best_bid_qty": "1",
            "best_ask_qty": "1",
            "top_liquidity_usdt": "49995",
        },
    })

    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    raw_orderbook = {
        "lastUpdate": now_ms,
        "bids": [["49995", "1.0"]],
        "asks": [["50005", "1.0"]],
    }
    client = TestClient(_build_app())
    payload = _valid_payload(
        order_book_snapshot=raw_orderbook,
        use_live_read_only_snapshot=True,
    )
    resp = client.post("/trading-bot/main/dry-run-preview", json=payload)

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "dry_run_ready"
    assert data["order_submitted"] is False
    assert data["execution_authorized"] is False
    assert data["live_orders_enabled"] is False
    assert data["preflight"]["ready_for_manual_review"] is True


def test_dry_run_preview_live_snapshot_without_key_returns_409(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _raise_missing(_user_id):
        raise _missing_key_exc()

    monkeypatch.setattr(trading_bot_router, "_load_user_nobitex_client_for_main", _raise_missing)
    _patch_live_context(monkeypatch, {})

    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    raw_orderbook = {
        "lastUpdate": now_ms,
        "bids": [["49995", "1.0"]],
        "asks": [["50005", "1.0"]],
    }
    client = TestClient(_build_app())
    payload = _valid_payload(
        order_book_snapshot=raw_orderbook,
        use_live_read_only_snapshot=True,
    )
    resp = client.post("/trading-bot/main/dry-run-preview", json=payload)

    assert resp.status_code == 409
    assert resp.json()["detail"]["blocker"] == "nobitex_api_key_not_configured"
