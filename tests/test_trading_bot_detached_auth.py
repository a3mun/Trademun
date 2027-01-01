from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.routing import APIRoute

from api.deps import get_current_user_detached

from api.routers import trading_bot


class _TrackedSession:
    def __init__(self):
        self.closed = False
        self.commits = 0

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.closed = True

    def commit(self):
        self.commits += 1


def test_bot_subscription_check_closes_session_before_endpoint_work(monkeypatch):
    session = _TrackedSession()
    user = SimpleNamespace(id=42, is_admin=False)
    monkeypatch.setattr(trading_bot, "Session", lambda _engine: session)
    monkeypatch.setattr(trading_bot, "sync_subscription_status", lambda *_args: False)
    monkeypatch.setattr(
        trading_bot,
        "get_current_bot_subscription",
        lambda *_args: SimpleNamespace(id=7),
    )

    assert trading_bot.require_bot_subscription(user) is user
    assert session.closed


def test_bot_subscription_check_commits_sync_then_closes_session(monkeypatch):
    session = _TrackedSession()
    user = SimpleNamespace(id=43, is_admin=False)
    monkeypatch.setattr(trading_bot, "Session", lambda _engine: session)
    monkeypatch.setattr(trading_bot, "sync_subscription_status", lambda *_args: True)
    monkeypatch.setattr(
        trading_bot,
        "get_current_bot_subscription",
        lambda *_args: SimpleNamespace(id=8),
    )

    assert trading_bot.require_bot_subscription(user) is user
    assert session.commits == 1
    assert session.closed


def test_bot_subscription_check_denies_without_addon_and_closes_session(monkeypatch):
    session = _TrackedSession()
    user = SimpleNamespace(id=44, is_admin=False)
    monkeypatch.setattr(trading_bot, "Session", lambda _engine: session)
    monkeypatch.setattr(trading_bot, "sync_subscription_status", lambda *_args: False)
    monkeypatch.setattr(trading_bot, "get_current_bot_subscription", lambda *_args: None)

    with pytest.raises(HTTPException) as error:
        trading_bot.require_bot_subscription(user)

    assert error.value.status_code == 403
    assert error.value.detail == "trading_bot_addon_required"
    assert session.closed


def test_admin_bot_subscription_bypass_does_not_open_session(monkeypatch):
    user = SimpleNamespace(id=45, is_admin=True)

    def unexpected_session(_engine):
        raise AssertionError("admins do not need a subscription lookup")

    monkeypatch.setattr(trading_bot, "Session", unexpected_session)
    assert trading_bot.require_bot_subscription(user) is user


def _dependency_calls(dependant):
    yield dependant.call
    for child in dependant.dependencies:
        yield from _dependency_calls(child)


def test_all_trading_bot_routes_use_detached_identity_dependencies():
    routes = [route for route in trading_bot.router.routes if isinstance(route, APIRoute)]
    assert routes
    for route in routes:
        calls = tuple(_dependency_calls(route.dependant))
        assert get_current_user_detached in calls, route.path
        assert all(
            getattr(call, "__name__", "") != "get_current_user"
            for call in calls
        ), route.path
