from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.deps import get_current_user_detached
from api.routers import trading_bot as trading_bot_router
from api.routers.trading_bot import require_bot_subscription, router


def _build_app(*, authenticated: bool) -> FastAPI:
    app = FastAPI()
    app.include_router(router)
    if authenticated:
        fake_user = SimpleNamespace(id="user-1", is_admin=True)
        app.dependency_overrides[get_current_user_detached] = lambda: fake_user
        app.dependency_overrides[require_bot_subscription] = lambda: fake_user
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
        **overrides,
    }


def test_manual_entry_requires_auth() -> None:
    client = TestClient(_build_app(authenticated=False))
    payload = _valid_payload(observed_at=datetime.now(timezone.utc).isoformat())
    resp = client.post("/trading-bot/main/manual-entry", json=payload)
    assert resp.status_code in (401, 403)


def test_manual_entry_locked_by_default_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", raising=False)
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

    def _fake_resolve_callbacks(*, user, body):
        del user, body
        return {
            "submit_entry_fn": lambda: {"order_id": 7001},
            "fetch_order_fn": lambda order_id: _entry_order(now, id=order_id),
            "fetch_positions_fn": lambda: [_entry_position(now)],
            "submit_oco_leg_fn": lambda leg: (
                submitted_legs.append(leg) or {"status": "ok", "target": leg.get("target")}
            ),
            "submitted_at": now,
        }

    monkeypatch.setattr(trading_bot_router, "_resolve_main_execution_callbacks", _fake_resolve_callbacks)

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
