import asyncio
from types import SimpleNamespace

from sqlalchemy.exc import TimeoutError as SQLAlchemyTimeoutError

from api import database
from api.main import database_pool_timeout_handler


def test_pool_metrics_snapshot_reads_sqlalchemy_pool_counters(monkeypatch):
    pool = SimpleNamespace(
        size=lambda: 5,
        checkedin=lambda: 4,
        checkedout=lambda: 1,
        overflow=lambda: 0,
    )
    monkeypatch.setattr(database, "engine", SimpleNamespace(pool=pool))

    assert database.get_pool_metrics() == {
        "size": 5,
        "checked_in": 4,
        "checked_out": 1,
        "overflow": 0,
    }


def test_database_pool_timeout_returns_retryable_503():
    request = SimpleNamespace(url=SimpleNamespace(path="/analyze"))
    response = asyncio.run(
        database_pool_timeout_handler(
            request, SQLAlchemyTimeoutError("connection pool exhausted")
        )
    )

    assert response.status_code == 503
    assert response.headers["retry-after"] == "5"
    assert response.body == b'{"detail":"database_busy_try_again"}'
