"""Step 5D unit tests for secret-redacting audit log builder and gate status endpoint."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.routers import trading_bot as trading_bot_router
from services.nobitex_api_key_client import NobitexApiKeyClient
from services.trading_bot_main_audit_log import (
    MAIN_AUDIT_EVENT_TYPES,
    REDACTED,
    MainAuditLogError,
    build_main_audit_event,
)


def _make_test_app(*, authenticated: bool = True) -> FastAPI:
    app = FastAPI()
    app.include_router(trading_bot_router.router)
    if authenticated:
        fake_user = SimpleNamespace(id="user-5d-test")
        app.dependency_overrides[trading_bot_router.get_current_user_detached] = lambda: fake_user
        if hasattr(trading_bot_router, "require_bot_subscription"):
            app.dependency_overrides[trading_bot_router.require_bot_subscription] = lambda: fake_user
    return app


def test_audit_event_redacts_nested_secrets() -> None:
    raw_secrets = (
        "RAW_API_KEY_123",
        "RAW_API_SECRET_456",
        "RAW_PRIVATE_KEY_789",
        "RAW_TOKEN_ABC",
        "RAW_SIG_DEF",
        "RAW_PASSWORD_GHI",
        "Bearer RAW_AUTH_JKL",
        "session=RAW_COOKIE_MNO",
    )
    event = build_main_audit_event(
        event_type="gate_evaluated",
        user_id="u-42",
        symbol="btcusdt",
        status="blocked",
        metadata={
            "api_key": raw_secrets[0],
            "api-secret": raw_secrets[1],
            "private_key": raw_secrets[2],
            "token": raw_secrets[3],
            "signature": raw_secrets[4],
            "password": raw_secrets[5],
            "Authorization": raw_secrets[6],
            "cookie": raw_secrets[7],
            "qty": "0.01",
            "note": "safe-note",
            "nested_dict": {
                "api_key": raw_secrets[0],
                "note": "inner-safe",
            },
            "items": [
                {"token": raw_secrets[3], "note": "item-safe"},
            ],
        },
    )

    assert event["symbol"] == "BTCUSDT"
    assert event["status"] == "blocked"
    meta = event["metadata"]
    for key in (
        "api_key",
        "api-secret",
        "private_key",
        "token",
        "signature",
        "password",
        "Authorization",
        "cookie",
    ):
        assert meta[key] == REDACTED
    assert meta["nested_dict"]["api_key"] == REDACTED
    assert meta["items"][0]["token"] == REDACTED
    assert meta["qty"] == "0.01"
    assert meta["note"] == "safe-note"
    assert meta["nested_dict"]["note"] == "inner-safe"
    assert meta["items"][0]["note"] == "item-safe"

    serialized = json.dumps(event)
    for raw in raw_secrets:
        assert raw not in serialized


def test_audit_event_caps_long_strings() -> None:
    long_str = "x" * 1000
    event = build_main_audit_event(
        event_type="preflight_blocked",
        user_id="u-42",
        blocker=long_str,
        metadata={"detail": long_str},
    )
    assert len(event["blocker"]) <= 128
    assert len(event["metadata"]["detail"]) <= 256


def test_audit_event_rejects_invalid_event_type_and_empty_user() -> None:
    with pytest.raises(MainAuditLogError):
        build_main_audit_event(event_type="unknown_event", user_id="u-1")
    with pytest.raises(MainAuditLogError):
        build_main_audit_event(event_type="", user_id="u-1")
    with pytest.raises(MainAuditLogError):
        build_main_audit_event(event_type="gate_evaluated", user_id="   ")


def test_audit_event_supports_all_defined_types() -> None:
    assert len(MAIN_AUDIT_EVENT_TYPES) == 14
    assert {
        "manual_external_position_close_submitted",
        "manual_external_position_close_halted",
    }.issubset(MAIN_AUDIT_EVENT_TYPES)
    for ev_type in MAIN_AUDIT_EVENT_TYPES:
        event = build_main_audit_event(event_type=ev_type, user_id="u-all")
        assert event["event_type"] == ev_type
        assert event["user_id"] == "u-all"
        assert isinstance(event["timestamp"], str)
        assert ("+00:00" in event["timestamp"]) or event["timestamp"].endswith("Z")


def test_gate_status_requires_auth() -> None:
    client = TestClient(_make_test_app(authenticated=False))
    resp = client.get("/trading-bot/main/gate-status")
    assert resp.status_code in (401, 403)


def test_gate_status_returns_locked_defaults() -> None:
    client = TestClient(_make_test_app(authenticated=True))
    resp = client.get("/trading-bot/main/gate-status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert body["execution_authorized"] is False
    assert body["live_orders_enabled"] is False
    assert body["mode"] == "semi_auto"
    assert body["manual_approval_required"] is True
    assert body["withdrawals_enabled"] is False
    assert body["allowed_user_count"] == 0
    assert body["allowed_symbol_count"] == 0
    assert body["max_margin_per_order"] is None
    assert body["trade_allowlist_locked"] is True
    assert body["owner_activation_required"] is True


def test_gate_status_never_calls_nobitex_write_methods(monkeypatch: pytest.MonkeyPatch) -> None:
    def _forbidden(*args, **kwargs):
        raise AssertionError("Nobitex write method must never be called by GET /main/gate-status")

    monkeypatch.setattr(NobitexApiKeyClient, "add_margin_order", _forbidden)
    monkeypatch.setattr(NobitexApiKeyClient, "cancel_order", _forbidden)
    monkeypatch.setattr(NobitexApiKeyClient, "close_position", _forbidden)

    client = TestClient(_make_test_app(authenticated=True))
    resp = client.get("/trading-bot/main/gate-status")
    assert resp.status_code == 200
