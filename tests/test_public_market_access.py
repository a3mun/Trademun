from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from api.routers import analyze as analyze_router
from api.routers import orderbook as orderbook_router
from api.routers import symbols as symbols_router
from api.deps import (
    get_current_user_detached,
    require_access,
    require_access_detached,
)
from services.ws_manager import Connection, WSManager


def test_public_levels_returns_only_safe_price_fields(monkeypatch):
    captured = {}

    async def fake_run_analysis(request, func, **kwargs):
        captured.update(kwargs)
        return {
            "price": 100.0,
            "support": 90.0,
            "resistance": 110.0,
            "pivots": {"s1": 91.0, "s2": 88.0, "r1": 109.0, "r2": 112.0, "secret": "drop"},
            "signal": "LONG",
            "direction": "long",
            "confidence": 99,
            "entry": 99.0,
            "sl": 80.0,
            "tp": 130.0,
        }

    monkeypatch.setattr(analyze_router, "rate_limit_for", lambda *args, **kwargs: None)
    monkeypatch.setattr(analyze_router, "run_analysis", fake_run_analysis)

    result = asyncio.run(
        analyze_router.public_levels_endpoint(
            request=SimpleNamespace(),
            ticker="BTC-USD",
            source="nobitex",
        )
    )

    assert set(result) == {"ok", "ticker", "source", "price", "support", "resistance", "pivots"}
    assert result["pivots"] == {"s1": 91.0, "s2": 88.0, "s3": None, "r1": 109.0, "r2": 112.0, "r3": None}
    assert "signal" not in result and "confidence" not in result and "tp" not in result
    assert captured["skip_record"] is True
    assert captured["include_extras"] is False


def test_public_levels_rejects_unknown_source(monkeypatch):
    monkeypatch.setattr(analyze_router, "rate_limit_for", lambda *args, **kwargs: None)

    async def should_not_run(*args, **kwargs):
        raise AssertionError("analyzer must not run for invalid source")

    monkeypatch.setattr(analyze_router, "run_in_threadpool", should_not_run)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            analyze_router.public_levels_endpoint(
                request=SimpleNamespace(),
                ticker="BTC-USD",
                source="unknown",
            )
        )
    assert exc.value.status_code == 400


def test_guest_websocket_starts_quote_producer_only():
    class DummyWebSocket:
        pass

    async def run():
        manager = WSManager()
        connection = Connection(
            ws=DummyWebSocket(),
            id="guest-test",
            public_quotes_only=True,
        )
        await manager.start_producers(connection)
        assert connection.quote_task is not None
        assert connection.orderbook_task is None
        assert connection.signal_task is None
        await manager.stop_producers(connection)

    asyncio.run(run())


def test_private_analysis_routes_have_server_side_access_guard():
    protected_paths = {"/analyze", "/analyze/multi", "/analyze/deep", "/analyze/sparkline", "/analyze/multi-stream"}
    found = set()
    for route in analyze_router.router.routes:
        if getattr(route, "path", None) in protected_paths:
            calls = {dependency.call for dependency in route.dependant.dependencies}
            expected_guard = (
                require_access_detached
                if route.path == "/analyze/multi-stream"
                else require_access
            )
            assert expected_guard in calls
            found.add(route.path)
    assert found == protected_paths


def test_quote_batch_authentication_closes_before_quote_fetches():
    route = next(
        route for route in analyze_router.router.routes
        if getattr(route, "path", None) == "/analyze/quotes"
    )
    calls = {dependency.call for dependency in route.dependant.dependencies}
    assert get_current_user_detached in calls


def test_public_market_routes_do_not_inherit_analysis_guard():
    public_paths = {"/analyze/public-levels", "/analyze/quote", "/analyze/fear-greed"}
    found = {
        route.path
        for route in analyze_router.router.routes
        if getattr(route, "path", None) in public_paths
    }
    assert found == public_paths
    for route in orderbook_router.router.routes:
        assert require_access not in {
            dependency.call for dependency in route.dependant.dependencies
        }


def test_symbol_catalog_routes_are_public_for_guest_market_selection():
    assert symbols_router.router.dependencies == []
    expected = {
        "/symbols",
        "/symbols/popular",
        "/symbols/search",
        "/symbols/forex",
        "/symbols/iran-stocks",
        "/symbols/sources",
        "/symbols/iran-prices",
    }
    found = {route.path for route in symbols_router.router.routes}
    assert expected <= found
