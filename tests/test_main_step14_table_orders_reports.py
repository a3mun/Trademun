from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

import api.routers.trading_bot as trading_bot_router


def _build_app(authenticated: bool = True, user_id: int | str = "user-1") -> FastAPI:
    app = FastAPI()
    app.include_router(trading_bot_router.router)
    if authenticated:
        fake_user = SimpleNamespace(id=user_id, is_admin=True)
        app.dependency_overrides[trading_bot_router.get_current_user_detached] = (
            lambda: fake_user
        )
        app.dependency_overrides[trading_bot_router.require_bot_subscription] = (
            lambda: None
        )
    return app


def test_main_default_view_mode_is_table_in_panel() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    panel_path = (
        repo_root
        / "frontend"
        / "src"
        / "components"
        / "trading-bot"
        / "TradingBotPanel.tsx"
    )
    content = panel_path.read_text(encoding="utf-8")

    assert (
        'const [mainPositionDisplayMode, setMainPositionDisplayMode] = useState<"table" | "cards">("table");'
        in content
    )
    assert (
        'const [paperPositionDisplayMode, setPaperPositionDisplayMode] = useState<"table" | "cards">("table");'
        in content
    )
    assert "\u0628\u0631\u0631\u0633\u06cc \u0648 \u062b\u0628\u062a \u062f\u0633\u062a\u06cc" in content
    assert "\u0633\u0641\u0627\u0631\u0634\u0627\u062a \u0628\u0627\u0632 \u0646\u0648\u0628\u06cc\u062a\u06a9\u0633" in content
    assert "\u0645\u0639\u0627\u0645\u0644\u0627\u062a \u0631\u0628\u0627\u062a\u06cc" in content
    assert "\u0647\u0645\u0647 \u0645\u0639\u0627\u0645\u0644\u0627\u062a \u0646\u0648\u0628\u06cc\u062a\u06a9\u0633" in content


def test_open_orders_and_trade_history_require_auth() -> None:
    client = TestClient(_build_app(authenticated=False))

    open_orders_resp = client.get("/trading-bot/main/open-orders")
    trade_history_resp = client.get("/trading-bot/main/trade-history")
    ledger_resp = client.get("/trading-bot/main/orders")

    assert open_orders_resp.status_code in (401, 403)
    assert trade_history_resp.status_code in (401, 403)
    assert ledger_resp.status_code in (401, 403)


def test_main_order_ledger_list_is_paginated_and_redacts_raw_payloads(monkeypatch: Any) -> None:
    now = datetime(2026, 12, 31, 10, 0, tzinfo=timezone.utc)
    row = SimpleNamespace(
        id=55,
        market_symbol="BTCUSDT",
        timeframe="15m",
        direction="long",
        leverage="3",
        state="protection_active",
        entry_order_id=7001,
        position_id=9901,
        last_error_code=None,
        exit_orders_json=json.dumps([
            {
                "target": "TP1",
                "amount": "0.002",
                "take_profit_price": "51000",
                "stop_price": "49000",
                "stop_limit_price": "48950",
                "state": "active",
                "exchange_order_ids": [8101, 8102],
            }
        ]),
        created_at=now,
        submitted_at=now,
        last_reconciled_at=now,
        updated_at=now,
        request_json='{"api_key":"must-not-leak"}',
        response_json='{"token":"must-not-leak"}',
    )
    calls: list[dict[str, Any]] = []

    def _list_orders(session, *, user_id: int, limit: int, offset: int):
        del session
        calls.append({"user_id": user_id, "limit": limit, "offset": offset})
        return [row], True

    monkeypatch.setattr(trading_bot_router, "list_user_main_orders", _list_orders)
    app = _build_app(authenticated=True, user_id=1)
    app.dependency_overrides[trading_bot_router.get_session] = lambda: SimpleNamespace()
    client = TestClient(app)

    resp = client.get("/trading-bot/main/orders?limit=5&offset=10")

    assert resp.status_code == 200
    data = resp.json()
    assert calls == [{"user_id": 1, "limit": 5, "offset": 10}]
    assert data["next_offset"] == 11
    assert data["has_more"] is True
    assert data["execution_authorized"] is False
    assert data["live_order_submitted"] is False
    assert data["orders"][0]["ledger_order_id"] == 55
    assert data["orders"][0]["exit_protection"][0] == {
        "target": "TP1",
        "amount": "0.002",
        "take_profit_price": "51000",
        "stop_price": "49000",
        "stop_limit_price": "48950",
        "state": "active",
        "exchange_order_ids": [8101, 8102],
        "failure_code": None,
    }
    assert "must-not-leak" not in resp.text


def test_open_orders_graceful_when_not_connected(monkeypatch: Any) -> None:
    def _raise_not_configured(user_id: str) -> Any:
        raise HTTPException(
            status_code=409,
            detail={"blocker": "nobitex_api_key_not_configured"},
        )

    monkeypatch.setattr(
        trading_bot_router,
        "_load_user_nobitex_client_for_main",
        _raise_not_configured,
    )
    client = TestClient(_build_app(authenticated=True))

    resp = client.get("/trading-bot/main/open-orders")

    assert resp.status_code == 200
    assert resp.json() == {"ok": True, "connected": False, "orders": []}


def test_trade_history_graceful_when_not_connected(monkeypatch: Any) -> None:
    def _raise_not_configured(user_id: str) -> Any:
        raise HTTPException(
            status_code=409,
            detail={"blocker": "nobitex_api_key_not_configured"},
        )

    monkeypatch.setattr(
        trading_bot_router,
        "_load_user_nobitex_client_for_main",
        _raise_not_configured,
    )
    client = TestClient(_build_app(authenticated=True))

    resp = client.get("/trading-bot/main/trade-history")

    assert resp.status_code == 200
    assert resp.json() == {"ok": True, "connected": False, "trades": []}


def test_open_orders_and_trade_history_map_safe_fields_without_writes(
    monkeypatch: Any,
) -> None:
    class _ReadOnlyNobitexClient:
        def list_orders(self, *, status: str, trade_type: str) -> dict[str, Any]:
            assert status == "open"
            assert trade_type == "margin"
            return {
                "orders": [
                    {
                        "id": 101,
                        "srcCurrency": "btc",
                        "dstCurrency": "usdt",
                        "type": "BUY",
                        "execution": "LIMIT",
                        "price": "95000.0",
                        "amount": "0.01",
                        "matchedAmount": "0.002",
                        "status": "Active",
                        "created_at": "2026-12-30T10:00:00Z",
                        "api_key": "secret-api-key",
                        "token": "secret-token",
                    }
                ]
            }

        def list_positions(self, *, status: str, dst_currency: str) -> dict[str, Any]:
            assert status == "past"
            assert dst_currency == "usdt"
            return {
                "positions": [
                    {
                        "id": 202,
                        "srcCurrency": "eth",
                        "dstCurrency": "usdt",
                        "side": "SELL",
                        "leverage": "3",
                        "entryPrice": "3400.0",
                        "exitPrice": "3300.0",
                        "liability": "0.5",
                        "collateral": "566.67",
                        "pnl": "50.0",
                        "status": "Closed",
                        "closedAt": "2026-12-29T18:30:00Z",
                        "api_secret": "secret-value",
                    }
                ]
            }

        def place_order(self, *args: Any, **kwargs: Any) -> Any:
            raise AssertionError("Write method place_order must not be called")

        def cancel_order(self, *args: Any, **kwargs: Any) -> Any:
            raise AssertionError("Write method cancel_order must not be called")

        def close_position(self, *args: Any, **kwargs: Any) -> Any:
            raise AssertionError("Write method close_position must not be called")

    monkeypatch.setattr(
        trading_bot_router,
        "_load_user_nobitex_client_for_main",
        lambda user_id: _ReadOnlyNobitexClient(),
    )
    client = TestClient(_build_app(authenticated=True))

    orders_resp = client.get("/trading-bot/main/open-orders")
    assert orders_resp.status_code == 200
    orders_data = orders_resp.json()
    assert orders_data["ok"] is True
    assert orders_data["connected"] is True
    assert len(orders_data["orders"]) == 1
    order = orders_data["orders"][0]
    assert set(order.keys()) == {
        "order_id",
        "symbol",
        "side",
        "type",
        "price",
        "amount",
        "matched_amount",
        "status",
        "created_at",
    }
    assert order == {
        "order_id": 101,
        "symbol": "BTCUSDT",
        "side": "buy",
        "type": "limit",
        "price": "95000.0",
        "amount": "0.01",
        "matched_amount": "0.002",
        "status": "active",
        "created_at": "2026-12-30T10:00:00Z",
    }
    assert "secret-api-key" not in orders_resp.text
    assert "secret-token" not in orders_resp.text

    history_resp = client.get("/trading-bot/main/trade-history")
    assert history_resp.status_code == 200
    history_data = history_resp.json()
    assert history_data["ok"] is True
    assert history_data["connected"] is True
    assert len(history_data["trades"]) == 1
    trade = history_data["trades"][0]
    assert set(trade.keys()) == {
        "position_id",
        "symbol",
        "side",
        "leverage",
        "entry_price",
        "exit_price",
        "amount",
        "collateral",
        "realized_pnl",
        "status",
        "opened_at",
        "closed_at",
        "is_estimated_pnl",
    }
    assert trade == {
        "position_id": 202,
        "symbol": "ETHUSDT",
        "side": "sell",
        "leverage": "3",
        "entry_price": "3400.0",
        "exit_price": "3300.0",
        "amount": "0.5",
        "collateral": "566.67",
        "realized_pnl": "50.0",
        "status": "closed",
        "opened_at": None,
        "closed_at": "2026-12-29T18:30:00Z",
        "is_estimated_pnl": False,
    }
    assert "secret-value" not in history_resp.text
