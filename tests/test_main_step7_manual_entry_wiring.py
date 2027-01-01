from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from api.deps import get_current_user_detached
from api.database import get_session
from api.routers import trading_bot as trading_bot_router
from services import trading_bot_main_order_ledger, trading_bot_main_snapshot_adapter, trading_bot_paper_orderbook
from api.routers.trading_bot import require_bot_subscription, router


class _FakeSession:
    def exec(self, *_args, **_kwargs):
        return SimpleNamespace(first=lambda: SimpleNamespace(settings_json="{}"))

    def commit(self):
        return None

    def rollback(self):
        return None


def _build_app(*, authenticated: bool) -> FastAPI:
    app = FastAPI()
    app.include_router(router)
    if authenticated:
        fake_user = SimpleNamespace(id=1, is_admin=True)
        app.dependency_overrides[get_current_user_detached] = lambda: fake_user
        app.dependency_overrides[require_bot_subscription] = lambda: fake_user
        app.dependency_overrides[get_session] = lambda: _FakeSession()
    return app


def _valid_payload(*, observed_at: str, manual_approval_confirmed: bool = False) -> dict:
    return {
        "symbol": "BTCUSDT",
        "side": "long",
        "entry_price": 50000,
        "stop_loss": 49000,
        "leverage": 2,
        "margin_usdt": 100,
        "min_notional": 5,
        "manual_approval_confirmed": manual_approval_confirmed,
        "idempotency_key": "manual-entry-test-0001",
        "order_book_snapshot": {
            "observed_at": observed_at,
            "best_bid": "49995",
            "best_ask": "50005",
            "top_liquidity_usdt": "10000",
        },
        "account_snapshot": {"settings": {"allocation_usdt": "1000"}},
    }


def _entry_order(now: datetime, **overrides) -> dict:
    return {
        "id": 7001,
        "tradeType": "Margin",
        "type": "buy",
        "side": "open",
        "status": "Done",
        "srcCurrency": "Bitcoin",
        "dstCurrency": "Tether",
        "amount": "0.00400000",
        "matchedAmount": "0.00400000",
        "leverage": "2",
        "created_at": (now + timedelta(milliseconds=100)).isoformat(),
        **overrides,
    }


def _entry_position(now: datetime, **overrides) -> dict:
    return {
        "id": 9901,
        "srcCurrency": "btc",
        "dstCurrency": "usdt",
        "side": "buy",
        "status": "Open",
        "leverage": "2",
        "createdAt": (now + timedelta(milliseconds=200)).isoformat(),
        "openedAt": (now + timedelta(seconds=2)).isoformat(),
        "delegatedAmount": "0.004",
        "liability": "0.004",
        "liabilityInOrder": "0",
        "assetInOrder": "0",
        "totalAsset": "250",
        **overrides,
    }


def _oco_pair_response(leg: dict[str, str], index: int) -> dict:
    tp_id = 8300 + index * 2
    sl_id = tp_id + 1
    return {
        "status": "ok",
        "orders": [
            {"id": tp_id, "pairId": sl_id, "type": "sell", "execution": "Limit", "status": "Active", "amount": leg["amount"], "price": leg["price"]},
            {"id": sl_id, "pairId": tp_id, "type": "sell", "execution": "StopLimit", "status": "Active", "amount": leg["amount"], "price": leg["stopLimitPrice"], "param1": leg["stopPrice"]},
        ],
    }


def test_manual_entry_requires_auth() -> None:
    client = TestClient(_build_app(authenticated=False))
    payload = _valid_payload(observed_at=datetime.now(timezone.utc).isoformat())
    resp = client.post("/trading-bot/main/manual-entry", json=payload)
    assert resp.status_code in (401, 403)


def test_manual_entry_locked_by_default_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", raising=False)
    monkeypatch.setattr(trading_bot_router, "has_unresolved_user_main_orders", lambda *_args, **_kwargs: False)
    client = TestClient(_build_app(authenticated=True))
    payload = _valid_payload(observed_at=datetime.now(timezone.utc).isoformat())
    resp = client.post("/trading-bot/main/manual-entry", json=payload)
    assert resp.status_code == 403
    detail = resp.json()["detail"]
    assert detail["blocker"] == "execution_not_authorized"
    assert detail["execution_authorized"] is False
    assert detail["live_orders_enabled"] is False


def test_manual_entry_requires_manual_approval_confirmed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", "true")
    monkeypatch.setattr(trading_bot_router, "has_unresolved_user_main_orders", lambda *_args, **_kwargs: False)
    client = TestClient(_build_app(authenticated=True))
    payload = _valid_payload(
        observed_at=datetime.now(timezone.utc).isoformat(),
        manual_approval_confirmed=False,
    )
    resp = client.post("/trading-bot/main/manual-entry", json=payload)
    assert resp.status_code == 403
    assert resp.json()["detail"]["blocker"] == "manual_approval_not_confirmed"


def test_manual_entry_returns_409_when_api_key_not_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", "true")
    monkeypatch.setattr(trading_bot_router, "has_unresolved_user_main_orders", lambda *_args, **_kwargs: False)
    monkeypatch.setattr(
        trading_bot_router,
        "_load_user_nobitex_client_for_main",
        lambda _user_id: (_ for _ in ()).throw(
            HTTPException(
                status_code=409,
                detail={"blocker": "nobitex_api_key_not_configured"},
            )
        ),
    )
    client = TestClient(_build_app(authenticated=True))
    payload = _valid_payload(
        observed_at=datetime.now(timezone.utc).isoformat(),
        manual_approval_confirmed=True,
    )
    resp = client.post("/trading-bot/main/manual-entry", json=payload)
    assert resp.status_code == 409
    assert resp.json()["detail"]["blocker"] == "nobitex_api_key_not_configured"


def test_manual_entry_succeeds_with_mocked_callbacks_and_redacted_audit_events(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", "true")
    now = datetime.now(timezone.utc)
    submitted_legs: list[dict[str, str]] = []
    monkeypatch.setattr(trading_bot_router, "has_unresolved_user_main_orders", lambda *_args, **_kwargs: False)

    reserved_liability = Decimal("0")

    def _fake_resolve_callbacks(*, user, body, client_loader=None, amount_step=None):
        del user, body

        def _fetch_positions() -> list[dict]:
            return [_entry_position(now, liabilityInOrder=format(reserved_liability, "f"))]

        def _submit_oco_leg(leg: dict[str, str]) -> dict:
            nonlocal reserved_liability
            index = len(submitted_legs)
            submitted_legs.append(leg)
            reserved_liability += Decimal(str(leg["amount"]))
            return _oco_pair_response(leg, index)

        return {
            "submit_entry_fn": lambda: {"order_id": 7001},
            "fetch_order_fn": lambda order_id: _entry_order(now, id=order_id),
            "fetch_positions_fn": _fetch_positions,
            "submit_oco_leg_fn": _submit_oco_leg,
            "submitted_at": now,
        }

    monkeypatch.setattr(trading_bot_router, "_resolve_main_execution_callbacks", _fake_resolve_callbacks)
    monkeypatch.setattr(trading_bot_router, "_load_user_nobitex_client_for_main", lambda _user_id: SimpleNamespace(_granted_permissions={"READ", "TRADE"}))
    monkeypatch.setattr(trading_bot_router, "normalize_main_trading_settings", lambda *_args, **_kwargs: {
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
    })
    monkeypatch.setattr(trading_bot_router, "_fresh_main_margin_market_catalog", lambda *_args, **_kwargs: {})
    monkeypatch.setattr(trading_bot_router, "available_nobitex_margin_symbols", lambda _catalog: [{
        "symbol": "BTCUSDT",
        "ticker": "BTC",
        "market_active": True,
        "pool_status": "active",
        "buy_enabled": True,
        "sell_enabled": True,
        "max_leverage": "10",
    }])
    monkeypatch.setattr(trading_bot_router, "fetch_public_market_rules", lambda **_kwargs: SimpleNamespace(
        amount_step=Decimal("0.0001"),
        price_step=Decimal("0.01"),
        min_notional=None,
    ))
    monkeypatch.setattr(trading_bot_paper_orderbook, "fetch_nobitex_paper_orderbook", lambda *_args, **_kwargs: SimpleNamespace(
        bids=((Decimal("49995"), Decimal("1")),),
        asks=((Decimal("50005"), Decimal("1")),),
        observed_at=now,
        last_trade_price=Decimal("50000"),
    ))
    monkeypatch.setattr(trading_bot_main_snapshot_adapter, "fetch_live_read_only_dry_run_snapshots", lambda *_args, **_kwargs: {
        "margin_wallet_payload": {"status": "ok", "wallets": [{"currency": "usdt", "activeBalance": "250"}]},
        "positions_payload": {"status": "ok", "hasNext": False, "positions": []},
        "past_positions_payload": {"status": "ok", "hasNext": False, "positions": []},
        "delegation_payload": {"status": "ok", "limits": {"buy": [{"leverage": "2", "limit": "500"}]}},
        "open_margin_orders": 0,
        "order_book_snapshot": {
            "observed_at": now.isoformat(),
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
    monkeypatch.setattr(trading_bot_router, "record_main_order_reconciliation", lambda *_args, **_kwargs: ledger_order)
    monkeypatch.setattr(trading_bot_router, "persist_main_order_oco_plan", lambda *_args, **_kwargs: (ledger_order, True))
    monkeypatch.setattr(trading_bot_router, "record_main_order_oco_pair_result", lambda *_args, **_kwargs: (ledger_order, True))

    client = TestClient(_build_app(authenticated=True))
    payload = _valid_payload(
        observed_at=now.isoformat(),
        manual_approval_confirmed=True,
    )
    resp = client.post("/trading-bot/main/manual-entry", json=payload)
    assert resp.status_code == 200
    data = resp.json()

    assert data["ok"] is True
    assert data["order_submitted"] is True
    assert data["mode"] == "semi_auto"
    assert data["manual_approval_required"] is True
    assert data["withdrawals_enabled"] is False
    assert isinstance(data["audit_events"], list) and len(data["audit_events"]) > 0
    assert len(submitted_legs) == 3


def test_main_dry_run_modal_conditional_unlock_contract() -> None:
    modal_path = (
        Path(__file__).resolve().parents[1]
        / "frontend"
        / "src"
        / "components"
        / "trading-bot"
        / "MainOrderDryRunModal.tsx"
    )
    content = modal_path.read_text(encoding="utf-8")
    for required in (
        "disabled",
        'aria-disabled="true"',
        "manualConfirmed",
        "canSubmitLive",
        "submitEnabled",
        "این سفارش واقعی را پس از بررسی قیمت، حجم، کارمزد و حد ضرر به‌صورت دستی تأیید می‌کنم",
        "اجرای واقعی قفل است",
    ):
        assert required in content
    for forbidden in (
        "api.post",
        "axios.post",
        "fetch(",
        "add_margin_order",
        "/margin/orders/add",
        "/positions/",
    ):
        assert forbidden not in content

@pytest.mark.parametrize(
    ("permissions", "expected_blocker"),
    [
        ({"TRADE"}, "nobitex_api_key_read_permission_required"),
        ({"READ"}, "nobitex_api_key_trade_permission_required"),
        ({"READ", "TRADE", "WITHDRAW"}, "nobitex_api_key_withdraw_permission_forbidden"),
    ],
)
def test_main_entry_requires_read_and_trade_without_withdraw(
    permissions: set[str], expected_blocker: str,
) -> None:
    from fastapi import HTTPException

    body = trading_bot_router.MainManualEntryRequest(**_valid_payload(
        observed_at=datetime.now(timezone.utc).isoformat(),
        manual_approval_confirmed=True,
    ))
    fake_client = SimpleNamespace(_granted_permissions=permissions)
    with pytest.raises(HTTPException) as exc:
        trading_bot_router._resolve_main_execution_callbacks(
            user=SimpleNamespace(id=1),
            body=body,
            client_loader=lambda _user_id: fake_client,
        )
    assert exc.value.status_code == 403
    assert exc.value.detail["blocker"] == expected_blocker


def test_main_entry_accepts_read_and_trade_permissions_without_withdraw() -> None:
    body = trading_bot_router.MainManualEntryRequest(**_valid_payload(
        observed_at=datetime.now(timezone.utc).isoformat(),
        manual_approval_confirmed=True,
    ))
    fake_client = SimpleNamespace(_granted_permissions={"READ", "TRADE"})
    callbacks = trading_bot_router._resolve_main_execution_callbacks(
        user=SimpleNamespace(id=1),
        body=body,
        client_loader=lambda _user_id: fake_client,
    )
    assert set(callbacks) >= {
        "submit_entry_fn", "fetch_order_fn", "fetch_positions_fn", "submit_oco_leg_fn",
    }
