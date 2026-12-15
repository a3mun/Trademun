"""
Security tests for the scoped, count-confirmed backtest reset endpoint.
"""

import asyncio
import inspect
from datetime import datetime, timezone

import httpx
import pytest
from sqlmodel import Session, select

from api.config import settings
from api.database import engine
from api.deps import reset_rate_limits
from api.main import app
from api.models import SignalLog

ADMIN_KEY = "test-admin-key-12345"


@pytest.fixture(autouse=True)
def clean_state():
    reset_rate_limits()
    with Session(engine) as session:
        for row in session.exec(select(SignalLog)).all():
            session.delete(row)
        session.commit()
    yield
    with Session(engine) as session:
        for row in session.exec(select(SignalLog)).all():
            session.delete(row)
        session.commit()
    reset_rate_limits()


@pytest.fixture
def client():
    transport = httpx.ASGITransport(app=app)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


@pytest.fixture
def seeded():
    with Session(engine) as session:
        # Fixed UTC timestamps keep SQLite comparisons deterministic on Windows
        # and Linux; the endpoint's count-confirmation behavior is unchanged.
        fixed_timestamp = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
        for i in range(3):
            session.add(
                SignalLog(
                    timestamp=fixed_timestamp,
                    ticker=f"TST{i}-USD",
                    name=f"Test {i}",
                    signal="LONG",
                    direction="long",
                    price=100.0,
                    sl=95.0,
                    tp=110.0,
                    tf="۵ دقیقه",
                    source="nobitex",
                )
            )
        session.commit()
    return 3


def reset_params(expected_count: int) -> dict[str, str | int]:
    # Keep the test range fixed and safely after the seeded fixture timestamp.
    return {
        "start_at": "2026-12-02T00:00:00Z",
        "end_at": "2026-12-11T00:00:00Z",
        "expected_count": expected_count,
    }


def count_signals() -> int:
    with Session(engine) as session:
        return len(session.exec(select(SignalLog)).all())


@pytest.mark.anyio
async def test_reset_requires_api_key(client, seeded, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_API_KEY", ADMIN_KEY)
    async with client as http:
        response = await http.delete("/backtest/reset", params=reset_params(seeded))
    assert response.status_code == 401
    assert "X-API-Key" in response.json()["detail"]
    assert count_signals() == seeded


@pytest.mark.anyio
async def test_empty_api_key_header_is_rejected(client, seeded, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_API_KEY", ADMIN_KEY)
    async with client as http:
        response = await http.delete(
            "/backtest/reset",
            params=reset_params(seeded),
            headers={"X-API-Key": ""},
        )
    assert response.status_code == 401
    assert count_signals() == seeded


@pytest.mark.anyio
async def test_wrong_key_is_rejected(client, seeded, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_API_KEY", ADMIN_KEY)
    async with client as http:
        response = await http.delete(
            "/backtest/reset",
            params=reset_params(seeded),
            headers={"X-API-Key": "wrong-key"},
        )
    assert response.status_code == 403
    assert count_signals() == seeded


@pytest.mark.anyio
async def test_unset_key_fails_closed(client, seeded, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_API_KEY", "")
    async with client as http:
        response = await http.delete(
            "/backtest/reset",
            params=reset_params(seeded),
            headers={"X-API-Key": "anything"},
        )
    assert response.status_code == 503
    assert count_signals() == seeded


@pytest.mark.anyio
async def test_correct_key_deletes_only_confirmed_range(client, seeded, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_API_KEY", ADMIN_KEY)
    async with client as http:
        response = await http.delete(
            "/backtest/reset",
            params=reset_params(seeded),
            headers={"X-API-Key": ADMIN_KEY},
        )
    assert response.status_code == 200
    assert response.json()["deleted"] == seeded
    assert count_signals() == 0


@pytest.mark.anyio
async def test_changed_count_returns_conflict_and_preserves_rows(client, seeded, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_API_KEY", ADMIN_KEY)
    async with client as http:
        response = await http.delete(
            "/backtest/reset",
            params=reset_params(seeded + 1),
            headers={"X-API-Key": ADMIN_KEY},
        )
    assert response.status_code == 409
    assert count_signals() == seeded


@pytest.mark.anyio
async def test_empty_database_reset_is_safe(client, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_API_KEY", ADMIN_KEY)
    async with client as http:
        response = await http.delete(
            "/backtest/reset",
            params=reset_params(0),
            headers={"X-API-Key": ADMIN_KEY},
        )
    assert response.status_code == 200
    assert response.json()["deleted"] == 0


def test_reset_uses_constant_time_key_comparison():
    from api.routers.backtest import _require_reset_admin

    source = inspect.getsource(_require_reset_admin)
    assert "secrets.compare_digest" in source
    assert "provided ==" not in source


@pytest.mark.anyio
async def test_read_only_backtest_stats_remain_public(client, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_API_KEY", ADMIN_KEY)
    async with client as http:
        response = await http.get("/backtest")
    assert response.status_code == 200
    assert "stats" in response.json()


@pytest.mark.anyio
async def test_health_remains_public(client):
    async with client as http:
        response = await http.get("/health")
    assert response.status_code == 200
