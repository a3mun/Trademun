from types import SimpleNamespace

from api import database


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
