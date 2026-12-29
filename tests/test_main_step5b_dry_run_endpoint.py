from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.deps import get_current_user_detached
from api.routers.trading_bot import require_bot_subscription, router as trading_bot_router
from services.nobitex_api_key_client import NobitexApiKeyClient


def _build_app(*, authenticated: bool) -> FastAPI:
    app = FastAPI()
    app.include_router(trading_bot_router)
    if authenticated:
        fake_user = SimpleNamespace(id=1, is_admin=False)
        app.dependency_overrides[get_current_user_detached] = lambda: fake_user
        app.dependency_overrides[require_bot_subscription] = lambda: fake_user
    return app


def _valid_payload(*, observed_at: str) -> dict:
    return {
        "symbol": "BTCUSDT",
        "side": "long",
        "entry_price": 50000,
        "stop_loss": 49000,
        "leverage": 2,
        "margin_usdt": 100,
        "min_notional": 5,
        "order_book_snapshot": {
            "observed_at": observed_at,
            "best_bid": "49995",
            "best_ask": "50005",
            "top_liquidity_usdt": "10000",
        }, "account_snapshot": {"settings": {"allocation_usdt": "1000"}},
    }


def test_dry_run_preview_requires_auth() -> None:
    client = TestClient(_build_app(authenticated=False))
    payload = _valid_payload(observed_at=datetime.now(timezone.utc).isoformat())
    resp = client.post("/trading-bot/main/dry-run-preview", json=payload)
    assert resp.status_code in (401, 403)


def test_dry_run_preview_valid_payload_returns_dry_run_ready() -> None:
    client = TestClient(_build_app(authenticated=True))
    payload = _valid_payload(observed_at=datetime.now(timezone.utc).isoformat())
    resp = client.post("/trading-bot/main/dry-run-preview", json=payload)
    assert resp.status_code == 200
    data = resp.json()

    assert data["ok"] is True
    assert data["status"] == "dry_run_ready"
    assert data["order_submitted"] is False
    assert data["execution_authorized"] is False
    assert data["live_orders_enabled"] is False
    assert data["withdrawals_enabled"] is False
    assert data["mode"] == "semi_auto"
    assert data["manual_approval_required"] is True
    assert data["gate"]["allowed"] is False

    pf = data["preflight"]
    assert pf["account_preflight_passed"] is True
    assert pf["order_book_checked"] is True
    assert pf["final_risk_checked"] is True
    assert pf["ready_for_manual_review"] is True
    assert pf["execution_authorized"] is False
    assert pf["live_orders_enabled"] is False

    assert float(data["plan"]["fee_rate_per_side_pct"]) == pytest.approx(0.13)
    assert len(data["plan"]["oco_legs"]) == 3


def test_dry_run_preview_stale_order_book_returns_preflight_blocked() -> None:
    client = TestClient(_build_app(authenticated=True))
    stale_ts = (datetime.now(timezone.utc) - timedelta(seconds=60)).isoformat()
    payload = _valid_payload(observed_at=stale_ts)
    resp = client.post("/trading-bot/main/dry-run-preview", json=payload)
    assert resp.status_code == 200
    data = resp.json()

    assert data["status"] == "preflight_blocked"
    assert data["preflight"]["ready_for_manual_review"] is False
    assert bool(data["preflight"]["order_book_blocker"])
    assert data["order_submitted"] is False


def test_dry_run_preview_rejects_invalid_stop_loss_direction() -> None:
    client = TestClient(_build_app(authenticated=True))
    payload = _valid_payload(observed_at=datetime.now(timezone.utc).isoformat())
    payload["stop_loss"] = 51000
    resp = client.post("/trading-bot/main/dry-run-preview", json=payload)
    assert resp.status_code == 422


def test_dry_run_preview_never_calls_nobitex_write_methods(monkeypatch: pytest.MonkeyPatch) -> None:
    def _forbid(*args, **kwargs):
        raise AssertionError("live write must never be called")

    monkeypatch.setattr(NobitexApiKeyClient, "add_margin_order", _forbid)
    monkeypatch.setattr(NobitexApiKeyClient, "cancel_order", _forbid)
    monkeypatch.setattr(NobitexApiKeyClient, "close_position", _forbid)

    client = TestClient(_build_app(authenticated=True))
    payload = _valid_payload(observed_at=datetime.now(timezone.utc).isoformat())
    resp = client.post("/trading-bot/main/dry-run-preview", json=payload)
    assert resp.status_code == 200


def test_main_dry_run_modal_keeps_live_submit_disabled() -> None:
    modal_path = (
        Path(__file__).resolve().parents[1]
        / "frontend"
        / "src"
        / "components"
        / "trading-bot"
        / "MainOrderDryRunModal.tsx"
    )
    content = modal_path.read_text(encoding="utf-8")
    assert "disabled" in content
    assert 'aria-disabled="true"' in content
    assert "اجرای واقعی قفل است تا تأیید نهایی مالک — فقط پیش‌نمایش" in content
    assert "api.post" not in content
    assert "fetch(" not in content
