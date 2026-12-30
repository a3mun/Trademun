"""Step 12 zero-network tests for funding reconciliation and /main/supervise-breakeven."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from api.deps import get_current_user_detached
from api.routers import trading_bot as trading_bot_router
from services.trading_bot_main_funding import reconcile_funding_rollover


def _make_app(*, authenticated: bool = True) -> FastAPI:
    app = FastAPI()
    app.include_router(trading_bot_router.router)
    if authenticated:
        app.dependency_overrides[get_current_user_detached] = (
            lambda: SimpleNamespace(id="user-1", is_admin=True)
        )
    return app


def _base_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "symbol": "BTCUSDT",
        "side": "long",
        "position_id": 101,
        "entry_price": "50000",
        "current_stop_price": "49000",
        "price_step": "1",
        "move_stop_to_breakeven_after_tp1": True,
        "tp1_filled": True,
        "position_snapshot": {
            "id": 101,
            "symbol": "BTCUSDT",
            "side": "long",
            "status": "open",
            "remaining_liability": "0.01",
        },
        "fee_rate_per_side": "0.0013",
        "already_moved_to_breakeven": False,
        "execute": False,
        "manual_approval_confirmed": False,
    }
    payload.update(overrides)
    return payload


def test_reconcile_funding_rollover_exact_match() -> None:
    result = reconcile_funding_rollover(
        local_accrued_usdt="1.25",
        exchange_reported_usdt="1.25",
    )
    assert result["status"] == "funding_matched"
    assert result["matched"] is True
    assert result["blocker"] is None
    assert result["diff_usdt"] == "0"


def test_reconcile_funding_rollover_within_tolerance() -> None:
    result = reconcile_funding_rollover(
        local_accrued_usdt="1.25",
        exchange_reported_usdt="1.259",
        tolerance_usdt="0.01",
    )
    assert result["status"] == "funding_matched"
    assert result["matched"] is True
    assert result["diff_usdt"] == "0.009"


def test_reconcile_funding_rollover_mismatch() -> None:
    result = reconcile_funding_rollover(
        local_accrued_usdt="1.25",
        exchange_reported_usdt="1.30",
        tolerance_usdt="0.01",
    )
    assert result["status"] == "funding_mismatch"
    assert result["matched"] is False
    assert result["blocker"] == "funding_diff_exceeds_tolerance"
    assert result["diff_usdt"] == "0.05"


@pytest.mark.parametrize(
    ("local", "exchange", "tolerance"),
    [
        ("NaN", "1.25", "0.01"),
        ("1.25", "Infinity", "0.01"),
        (None, "1.25", "0.01"),
        ("1.25", "1.25", "-0.01"),
    ],
)
def test_reconcile_funding_rollover_invalid_inputs(
    local: Any,
    exchange: Any,
    tolerance: Any,
) -> None:
    result = reconcile_funding_rollover(
        local_accrued_usdt=local,
        exchange_reported_usdt=exchange,
        tolerance_usdt=tolerance,
    )
    assert result["status"] == "funding_invalid_input"
    assert result["matched"] is False
    assert result["blocker"] == "invalid_amount"


def test_supervise_breakeven_requires_auth() -> None:
    client = TestClient(_make_app(authenticated=False))
    resp = client.post("/trading-bot/main/supervise-breakeven", json=_base_payload())
    assert resp.status_code in {401, 403}


def test_supervise_breakeven_plan_only_default_when_env_unset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", raising=False)
    client = TestClient(_make_app())
    resp = client.post("/trading-bot/main/supervise-breakeven", json=_base_payload())
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["status"] == "breakeven_move_planned"
    assert data["stop_moved"] is False
    assert data["new_stop_price"] == "50130"


def test_supervise_breakeven_execute_denied_when_env_unset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", raising=False)
    client = TestClient(_make_app())
    resp = client.post(
        "/trading-bot/main/supervise-breakeven",
        json=_base_payload(execute=True, manual_approval_confirmed=True),
    )
    assert resp.status_code == 403
    assert resp.json()["detail"]["blocker"] == "execution_not_authorized"


def test_supervise_breakeven_execute_denied_without_manual_approval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", "true")
    client = TestClient(_make_app())
    resp = client.post(
        "/trading-bot/main/supervise-breakeven",
        json=_base_payload(execute=True, manual_approval_confirmed=False),
    )
    assert resp.status_code == 403
    assert resp.json()["detail"]["blocker"] == "manual_approval_not_confirmed"


def test_supervise_breakeven_execute_missing_key_returns_409(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", "true")

    def _missing_key(_user_id: str) -> Any:
        raise HTTPException(
            status_code=409,
            detail={"blocker": "nobitex_api_key_not_configured"},
        )

    monkeypatch.setattr(trading_bot_router, "_load_user_nobitex_client_for_main", _missing_key)
    client = TestClient(_make_app())
    resp = client.post(
        "/trading-bot/main/supervise-breakeven",
        json=_base_payload(execute=True, manual_approval_confirmed=True),
    )
    assert resp.status_code == 409
    assert resp.json()["detail"]["blocker"] == "nobitex_api_key_not_configured"


def test_supervise_breakeven_execute_with_mocked_trade_only_callback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", "true")
    calls: list[dict[str, Any]] = []

    class _FakeTradeOnlyClient:
        _granted_permissions = ("TRADE",)

        def close_position(
            self,
            position_id: int,
            *,
            amount: str,
            price: str,
            execution: str,
            stop_price: str,
        ) -> dict[str, Any]:
            call = {
                "position_id": position_id,
                "amount": amount,
                "price": price,
                "execution": execution,
                "stop_price": stop_price,
            }
            calls.append(call)
            return {"status": "ok", "order": {"id": 9001, "stopPrice": stop_price}}

    monkeypatch.setattr(
        trading_bot_router,
        "_load_user_nobitex_client_for_main",
        lambda _user_id: _FakeTradeOnlyClient(),
    )
    client = TestClient(_make_app())
    resp = client.post(
        "/trading-bot/main/supervise-breakeven",
        json=_base_payload(execute=True, manual_approval_confirmed=True),
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["status"] == "breakeven_stop_moved"
    assert data["stop_moved"] is True
    assert data["new_stop_price"] == "50130"
    assert data["mode"] == "semi_auto"
    assert data["manual_approval_required"] is True
    assert data["withdrawals_enabled"] is False
    assert len(calls) == 1
    assert calls[0]["position_id"] == 101
    assert calls[0]["stop_price"] == "50130"
    assert isinstance(data.get("audit_events"), list)
    assert len(data["audit_events"]) >= 1
  
