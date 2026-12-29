from __future__ import annotations

import base64
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.routers import trading_bot as trading_bot_router
from services.nobitex_api_key_client import NobitexApiKeyClient, NobitexApiKeyError
from services.trading_bot_main_orchestrator import (
    LIVE_SEMI_AUTO_ENV_VAR,
    evaluate_manual_gate,
    load_main_manual_gate_policy_from_env,
)


class _DummyResponse:
    def __init__(self, status_code: int, payload: dict | None = None):
        self.status_code = status_code
        self._payload = payload if payload is not None else {"status": "ok"}

    def json(self) -> dict:
        return self._payload


class _DummySession:
    def __init__(self, status_code: int = 200, payload: dict | None = None):
        self.status_code = status_code
        self.payload = payload
        self.calls: list[dict] = []

    def request(self, method: str, url: str, **kwargs):
        self.calls.append({"method": method, "url": url, **kwargs})
        return _DummyResponse(self.status_code, self.payload)


def _make_client(session: _DummySession, permissions: tuple[str, ...] = ("READ",)) -> NobitexApiKeyClient:
    raw = bytes(range(32))
    private_key = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    return NobitexApiKeyClient(
        "public-test-key",
        private_key,
        session=session,
        clock=lambda: 1_800_000_000,
        granted_permissions=permissions,
    )


def _build_test_client() -> TestClient:
    app = FastAPI()
    app.include_router(trading_bot_router.router)
    app.dependency_overrides[trading_bot_router.get_current_user_detached] = lambda: SimpleNamespace(
        id="user-1",
        is_admin=True,
    )
    if hasattr(trading_bot_router, "require_bot_subscription"):
        app.dependency_overrides[trading_bot_router.require_bot_subscription] = lambda: SimpleNamespace(
            id="user-1",
            is_admin=True,
        )
    return TestClient(app)


def test_default_env_keeps_policy_gate_and_client_locked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(LIVE_SEMI_AUTO_ENV_VAR, raising=False)

    policy = load_main_manual_gate_policy_from_env()
    assert policy.execution_authorized is False
    assert policy.live_orders_enabled is False
    assert policy.mode == "semi_auto"
    assert policy.manual_approval_required is True
    assert policy.withdrawals_enabled is False
    assert policy.allow_all_subscribers is False
    assert policy.allow_all_settings_symbols is False

    client = _build_test_client()
    resp = client.get("/trading-bot/main/gate-status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["execution_authorized"] is False
    assert body["trade_allowlist_locked"] is True

    session = _DummySession()
    api_client = _make_client(session, permissions=("READ", "TRADE"))
    with pytest.raises(NobitexApiKeyError, match="live_order_execution_disabled_pending_owner_approval"):
        api_client.add_margin_order(
            src_currency="btc",
            dst_currency="usdt",
            order_type="buy",
            amount="0.001",
            price="50000",
        )
    assert len(session.calls) == 0


def test_env_enabled_unlocks_semi_auto_with_hard_invariants_locked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(LIVE_SEMI_AUTO_ENV_VAR, "true")

    policy = load_main_manual_gate_policy_from_env()
    assert policy.execution_authorized is True
    assert policy.live_orders_enabled is True
    assert policy.mode == "semi_auto"
    assert policy.manual_approval_required is True
    assert policy.withdrawals_enabled is False
    assert policy.max_margin_per_order is None
    assert policy.allow_all_subscribers is True
    assert policy.allow_all_settings_symbols is True


def test_evaluate_manual_gate_allows_subscriber_and_settings_symbol_only_with_manual_approval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(LIVE_SEMI_AUTO_ENV_VAR, "true")
    policy = load_main_manual_gate_policy_from_env()

    for sym in ("ETHUSDT", "SOLUSDT"):
        allowed = evaluate_manual_gate(
            policy,
            user_id="sub-99",
            symbol=sym,
            order_margin_usdt="50",
            manual_approval_confirmed=True,
        )
        assert allowed == {"allowed": True, "blocker": None}

        blocked = evaluate_manual_gate(
            policy,
            user_id="sub-99",
            symbol=sym,
            order_margin_usdt="50",
            manual_approval_confirmed=False,
        )
        assert blocked == {"allowed": False, "blocker": "manual_approval_not_confirmed"}


def test_nobitex_client_allows_trade_only_when_env_enabled_and_trade_permission_present(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(LIVE_SEMI_AUTO_ENV_VAR, "true")

    session_ok = _DummySession(status_code=200, payload={"status": "ok", "order": {"id": 123}})
    client_trade = _make_client(session_ok, permissions=("READ", "TRADE"))
    res = client_trade.add_margin_order(
        src_currency="btc",
        dst_currency="usdt",
        order_type="buy",
        amount="0.001",
        price="50000",
    )
    assert res["status"] == "ok"
    assert len(session_ok.calls) == 1
    assert session_ok.calls[0].get("allow_redirects") is False

    session_ro = _DummySession()
    client_ro = _make_client(session_ro, permissions=("READ",))
    with pytest.raises(NobitexApiKeyError, match="trade_permission_required"):
        client_ro.add_margin_order(
            src_currency="btc",
            dst_currency="usdt",
            order_type="buy",
            amount="0.001",
            price="50000",
        )
    assert len(session_ro.calls) == 0

    with pytest.raises(NobitexApiKeyError, match="unsupported_api_key_permission"):
        _make_client(_DummySession(), permissions=("READ", "TRADE", "WITHDRAW"))

    for code in (408, 429, 302):
        ambig_session = _DummySession(status_code=code)
        ambig_client = _make_client(ambig_session, permissions=("READ", "TRADE"))
        with pytest.raises(NobitexApiKeyError, match="nobitex_ambiguous_http_response"):
            ambig_client.add_margin_order(
                src_currency="btc",
                dst_currency="usdt",
                order_type="buy",
                amount="0.001",
                price="50000",
            )
        assert len(ambig_session.calls) == 1


def test_gate_status_endpoint_reflects_unlocked_semi_auto_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(LIVE_SEMI_AUTO_ENV_VAR, "true")
    client = _build_test_client()
    resp = client.get("/trading-bot/main/gate-status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["execution_authorized"] is True
    assert body["live_orders_enabled"] is True
    assert body["trade_allowlist_locked"] is False
    assert body["owner_activation_required"] is False
    assert body["mode"] == "semi_auto"
    assert body["manual_approval_required"] is True
    assert body["withdrawals_enabled"] is False
