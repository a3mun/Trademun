"""Runtime tests for the subscription gate used by private analysis routes."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from api import deps


class _FakeSession:
    def __init__(self, rows=None):
        self.rows = rows or []
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.closed = True

    def exec(self, _statement):
        # Mirror the SQL predicate used by user_has_access(status == "active").
        active_rows = [
            row for row in self.rows if getattr(row, "status", None) == "active"
        ]
        return SimpleNamespace(all=lambda: active_rows)


@pytest.fixture(autouse=True)
def _reset_access_state():
    deps.clear_access_cache()
    yield
    deps.clear_access_cache()


def test_require_access_is_open_only_when_explicitly_disabled(monkeypatch):
    monkeypatch.setattr(deps.settings, "ENFORCE_AUTH", False)

    def unexpected_auth(*_args, **_kwargs):
        raise AssertionError("authentication must be bypassed only in explicit dev mode")

    monkeypatch.setattr(deps, "get_current_user", unexpected_auth)
    assert deps.require_access(credentials=None) is None


def test_require_access_rejects_missing_or_invalid_auth(monkeypatch):
    monkeypatch.setattr(deps.settings, "ENFORCE_AUTH", True)

    def unauthenticated(*_args, **_kwargs):
        raise HTTPException(status_code=401, detail="login required")

    monkeypatch.setattr(deps, "get_current_user", unauthenticated)
    session = _FakeSession()
    monkeypatch.setattr(deps, "Session", lambda _engine: session)

    with pytest.raises(HTTPException) as exc:
        deps.require_access(credentials=None)

    assert exc.value.status_code == 401
    assert session.closed


def test_require_access_rejects_user_without_active_subscription(monkeypatch):
    monkeypatch.setattr(deps.settings, "ENFORCE_AUTH", True)
    user = SimpleNamespace(id=101, is_admin=False)
    monkeypatch.setattr(deps, "get_current_user", lambda *_args: user)
    monkeypatch.setattr(deps, "user_has_access", lambda *_args: False)
    session = _FakeSession()
    monkeypatch.setattr(deps, "Session", lambda _engine: session)

    with pytest.raises(HTTPException) as exc:
        deps.require_access(credentials=None)

    assert exc.value.status_code == 403
    assert exc.value.detail.startswith("SUBSCRIPTION_REQUIRED")
    assert session.closed


def test_require_access_allows_user_with_active_subscription(monkeypatch):
    monkeypatch.setattr(deps.settings, "ENFORCE_AUTH", True)
    user = SimpleNamespace(id=102, is_admin=False)
    monkeypatch.setattr(deps, "get_current_user", lambda *_args: user)
    monkeypatch.setattr(deps, "user_has_access", lambda *_args: True)
    session = _FakeSession()
    monkeypatch.setattr(deps, "Session", lambda _engine: session)

    assert deps.require_access(credentials=None) is user
    assert session.closed


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([], False),
        ([SimpleNamespace(status="expired", start_date=None, end_date=None)], False),
        (
            [
                SimpleNamespace(
                    status="active",
                    start_date=datetime.now(timezone.utc) - timedelta(days=1),
                    end_date=datetime.now(timezone.utc) - timedelta(seconds=1),
                )
            ],
            False,
        ),
        (
            [
                SimpleNamespace(
                    status="active",
                    start_date=datetime.now(timezone.utc) + timedelta(days=1),
                    end_date=datetime.now(timezone.utc) + timedelta(days=2),
                )
            ],
            False,
        ),
        (
            [
                SimpleNamespace(
                    status="active",
                    start_date=datetime.now(timezone.utc) - timedelta(days=1),
                    end_date=datetime.now(timezone.utc) + timedelta(days=1),
                )
            ],
            True,
        ),
    ],
)
def test_user_access_requires_current_active_subscription(monkeypatch, rows, expected):
    monkeypatch.setattr(
        "services.subscription_service.sync_subscription_status",
        lambda *_args: False,
    )
    user = SimpleNamespace(id=103, is_admin=False)
    assert deps.user_has_access(user, _FakeSession(rows)) is expected


def test_admin_always_has_access_without_subscription_lookup():
    user = SimpleNamespace(id=104, is_admin=True)
    assert deps.user_has_access(user, _FakeSession()) is True
