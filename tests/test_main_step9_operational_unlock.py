from __future__ import annotations

from types import SimpleNamespace

import pytest

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from api.routers import trading_bot


class _FakeExecResult:
    def __init__(self, row=None):
        self.row = row

    def first(self):
        return self.row


class _FakeSession:
    def __init__(self, order=None):
        self.order = order

    def exec(self, *_args, **_kwargs):
        return _FakeExecResult(self.order)


def _make_client(*, authenticated: bool = True, order=None) -> TestClient:
    app = FastAPI()
    app.include_router(trading_bot.router)

    def _fake_session():
        yield _FakeSession(order=order)

    app.dependency_overrides[trading_bot.get_session] = _fake_session
    if authenticated:
        user = SimpleNamespace(id=1, is_admin=True)
        app.dependency_overrides[trading_bot.get_current_user_detached] = lambda: user
        app.dependency_overrides[trading_bot.require_bot_subscription] = lambda: user
    return TestClient(app)


class _FakeNobitexClient:
    def __init__(self, permissions: set[str]):
        self._granted_permissions = permissions
        self.calls: list[tuple[int, dict]] = []

    def list_positions(self, *, status="active", **_kwargs):
        assert status == "active"
        return {
            "status": "ok",
            "hasNext": False,
            "positions": [{
                "id": 456,
                "srcCurrency": "btc",
                "dstCurrency": "usdt",
                "status": "Open",
                "delegatedAmount": "0.01",
            }],
        }

    def close_position(self, position_id: int, **kwargs):
        self.calls.append((position_id, kwargs))
        return {"status": "ok", "positionId": position_id}


def test_main_settings_default_env_stays_locked(monkeypatch):
    monkeypatch.delenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", raising=False)
    client = _make_client()

    resp = client.get("/trading-bot/main/settings")
    assert resp.status_code == 200
    data = resp.json()
    settings = data["settings"]

    assert data["execution_authorized"] is False
    assert data["live_orders_enabled"] is False
    assert settings["execution_authorized"] is False
    assert settings["live_orders_enabled"] is False
    assert settings["mode"] == "semi_auto"
    assert settings["manual_approval_required"] is True
    assert settings["withdrawals_enabled"] is False


def test_main_settings_env_enabled_overlays_execution_flags(monkeypatch):
    monkeypatch.setenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", "true")
    client = _make_client()

    resp = client.get("/trading-bot/main/settings")
    assert resp.status_code == 200
    data = resp.json()
    settings = data["settings"]

    assert data["execution_authorized"] is True
    assert data["live_orders_enabled"] is True
    assert settings["execution_authorized"] is True
    assert settings["live_orders_enabled"] is True
    assert settings["mode"] == "semi_auto"
    assert settings["manual_approval_required"] is True
    assert settings["withdrawals_enabled"] is False


def test_close_position_requires_auth():
    client = _make_client(authenticated=False)
    resp = client.post(
        "/trading-bot/main/close-position",
        json={"position_id": 123, "manual_approval_confirmed": True},
    )
    assert resp.status_code in (401, 403)


def test_close_position_locked_by_default_env(monkeypatch):
    monkeypatch.delenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", raising=False)
    client = _make_client()

    resp = client.post(
        "/trading-bot/main/close-position",
        json={"position_id": 123, "manual_approval_confirmed": True},
    )
    assert resp.status_code == 403
    assert resp.json()["detail"]["blocker"] == "execution_not_authorized"


def test_close_position_requires_manual_approval_confirmed(monkeypatch):
    monkeypatch.setenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", "true")
    client = _make_client()

    resp = client.post(
        "/trading-bot/main/close-position",
        json={"position_id": 123, "manual_approval_confirmed": False},
    )
    assert resp.status_code == 403
    assert resp.json()["detail"]["blocker"] == "manual_approval_not_confirmed"


def test_close_position_missing_key_returns_409(monkeypatch):
    monkeypatch.setenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", "true")

    def _missing_key(_user_id):
        raise HTTPException(
            status_code=409,
            detail={"blocker": "nobitex_api_key_not_configured"},
        )

    monkeypatch.setattr(trading_bot, "_load_user_nobitex_client_for_main", _missing_key)
    client = _make_client()

    resp = client.post(
        "/trading-bot/main/close-position",
        json={"position_id": 123, "manual_approval_confirmed": True},
    )
    assert resp.status_code == 409
    assert resp.json()["detail"]["blocker"] == "nobitex_api_key_not_configured"


def test_close_position_withdraw_and_missing_trade_permissions_rejected_403(monkeypatch):
    monkeypatch.setenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", "true")
    client = _make_client()

    withdraw_client = _FakeNobitexClient({"READ", "TRADE", "WITHDRAW"})
    monkeypatch.setattr(
        trading_bot,
        "_load_user_nobitex_client_for_main",
        lambda _user_id: withdraw_client,
    )
    resp = client.post(
        "/trading-bot/main/close-position",
        json={"position_id": 123, "manual_approval_confirmed": True},
    )
    assert resp.status_code == 403
    assert resp.json()["detail"]["blocker"] == "nobitex_api_key_withdraw_permission_forbidden"

    read_only_client = _FakeNobitexClient({"READ"})
    monkeypatch.setattr(
        trading_bot,
        "_load_user_nobitex_client_for_main",
        lambda _user_id: read_only_client,
    )
    resp = client.post(
        "/trading-bot/main/close-position",
        json={"position_id": 123, "manual_approval_confirmed": True},
    )
    assert resp.status_code == 403
    assert resp.json()["detail"]["blocker"] == "nobitex_api_key_trade_permission_required"


def _close_quote():
    return {
        "position": {"id": 456},
        "symbol": "BTCUSDT",
        "side": "long",
        "close_side": "sell",
        "amount": "0.01",
        "price": "50000",
        "orderbook_observed_at": "2026-12-30T08:00:00+00:00",
        "orderbook_age_ms": 150,
        "depth_quantity_at_price": "0.02",
        "unrealized_pnl": "0.25",
        "unrealized_pnl_percent": "2.5",
        "extension_fee": "0",
    }



def test_external_position_close_quote_uses_best_bid_for_long(monkeypatch):
    from datetime import datetime, timezone
    from decimal import Decimal
    from services import trading_bot_paper_orderbook

    class _PositionClient:
        def list_positions(self, *, status="active"):
            return {
                "status": "ok",
                "hasNext": False,
                "positions": [{
                    "id": 456,
                    "srcCurrency": "btc",
                    "dstCurrency": "usdt",
                    "side": "long",
                    "status": "Open",
                    "liability": "0.01",
                    "liabilityInOrder": "0",
                    "assetInOrder": "0",
                }],
            }

    monkeypatch.setattr(
        trading_bot,
        "available_nobitex_margin_symbols",
        lambda _catalog: [{"symbol": "BTCUSDT", "ticker": "BTCUSDT"}],
    )
    monkeypatch.setattr(
        trading_bot,
        "fetch_public_market_rules",
        lambda **_kwargs: SimpleNamespace(price_step=Decimal("1")),
    )
    monkeypatch.setattr(
        trading_bot_paper_orderbook,
        "fetch_nobitex_paper_orderbook",
        lambda *_args, **_kwargs: SimpleNamespace(
            observed_at=datetime.now(timezone.utc),
            best_bid=Decimal("50000"),
            best_ask=Decimal("50001"),
            bids=((Decimal("50000"), Decimal("0.02")),),
            asks=((Decimal("50001"), Decimal("0.02")),),
        ),
    )
    monkeypatch.setattr(
        trading_bot,
        "_fresh_main_margin_market_catalog",
        lambda _session, _user_id: {"markets": [{"symbol": "BTCUSDT", "ticker": "BTCUSDT"}]},
    )
    monkeypatch.setattr(
        trading_bot,
        "fetch_public_market_rules",
        lambda **_kwargs: SimpleNamespace(price_step=Decimal("1")),
    )
    quote = trading_bot._fresh_external_position_close_quote(
        client=_PositionClient(),
        session=_FakeSession(),
        user_id=1,
        position_id=456,
    )
    assert quote["close_side"] == "sell"
    assert quote["price"] == "50000"
    assert quote["amount"] == "0.01"


def test_close_preview_uses_fresh_orderbook_quote_without_submitting(monkeypatch):
    fake_client = _FakeNobitexClient({"READ"})
    monkeypatch.setattr(
        trading_bot,
        "_load_user_nobitex_client_for_main",
        lambda _user_id: fake_client,
    )
    monkeypatch.setattr(
        trading_bot,
        "_fresh_external_position_close_quote",
        lambda **_kwargs: _close_quote(),
    )
    client = _make_client()

    resp = client.get("/trading-bot/main/positions/456/close-preview")
    assert resp.status_code == 200
    quote = resp.json()["quote"]
    assert quote["price"] == "50000"
    assert quote["amount"] == "0.01"
    assert quote["price_source"] == "nobitex_orderbook_best_bid_ask"
    assert resp.json()["live_order_submitted"] is False
    assert fake_client.calls == []


def test_close_position_valid_mock_executes_once_at_revalidated_orderbook_quote(monkeypatch):
    monkeypatch.setenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", "true")
    fake_client = _FakeNobitexClient({"READ", "TRADE"})
    monkeypatch.setattr(
        trading_bot,
        "_load_user_nobitex_client_for_main",
        lambda _user_id: fake_client,
    )
    monkeypatch.setattr(
        trading_bot,
        "_fresh_external_position_close_quote",
        lambda **_kwargs: _close_quote(),
    )
    client = _make_client()

    resp = client.post(
        "/trading-bot/main/close-position",
        json={
            "position_id": 456,
            "symbol": "BTCUSDT",
            "amount": "0.01",
            "price": "50000",
            "manual_approval_confirmed": True,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert len(fake_client.calls) == 1
    assert fake_client.calls[0] == (456, {"amount": "0.01", "price": "50000"})
    assert data["mode"] == "semi_auto"
    assert data["manual_approval_required"] is True
    assert data["withdrawals_enabled"] is False
    assert isinstance(data["audit_events"], list) and len(data["audit_events"]) == 1


@pytest.mark.parametrize(
    "protected_state",
    ["protection_planned", "protection_installing", "protection_active", "reconciliation_required"],
)
def test_close_position_blocks_every_bot_owned_unresolved_oco_state(monkeypatch, protected_state):
    monkeypatch.setenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", "true")
    fake_client = _FakeNobitexClient({"READ", "TRADE"})
    monkeypatch.setattr(
        trading_bot,
        "_load_user_nobitex_client_for_main",
        lambda _user_id: fake_client,
    )
    monkeypatch.setattr(
        trading_bot,
        "_fresh_external_position_close_quote",
        lambda **_kwargs: _close_quote(),
    )
    order = SimpleNamespace(id=789, state=protected_state)
    client = _make_client(order=order)

    resp = client.post(
        "/trading-bot/main/close-position",
        json={
            "position_id": 456,
            "symbol": "BTCUSDT",
            "amount": "0.01",
            "price": "50000",
            "manual_approval_confirmed": True,
        },
    )

    assert resp.status_code == 409
    assert resp.json()["detail"]["blocker"] == (
        "main_bot_oco_protection_must_be_reconciled_before_manual_close"
    )
    assert resp.json()["detail"]["ledger_order_id"] == 789
    assert resp.json()["detail"]["order_state"] == protected_state
    assert fake_client.calls == []


def test_close_position_rejects_changed_orderbook_quote_without_submission(monkeypatch):
    monkeypatch.setenv("TRADEMUN_LIVE_SEMI_AUTO_ENABLED", "true")
    fake_client = _FakeNobitexClient({"READ", "TRADE"})
    monkeypatch.setattr(
        trading_bot,
        "_load_user_nobitex_client_for_main",
        lambda _user_id: fake_client,
    )
    monkeypatch.setattr(
        trading_bot,
        "_fresh_external_position_close_quote",
        lambda **_kwargs: {**_close_quote(), "price": "50001"},
    )
    client = _make_client()

    resp = client.post(
        "/trading-bot/main/close-position",
        json={
            "position_id": 456,
            "symbol": "BTCUSDT",
            "amount": "0.01",
            "price": "50000",
            "manual_approval_confirmed": True,
        },
    )
    assert resp.status_code == 409
    assert resp.json()["detail"] == "main_position_close_quote_changed"
    assert fake_client.calls == []
