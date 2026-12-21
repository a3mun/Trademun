from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import threading
import time

from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from api.models import SharedAnalysisCacheEntry
from services.shared_analysis_cache import get_or_compute_analysis_result


def make_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return engine


def test_shared_result_cache_reuses_payload_and_expires():
    engine = make_engine()
    with Session(engine) as db:
        calls = {"count": 0}

        def compute():
            calls["count"] += 1
            return {"BTC-USD": {"confidence": 72}}

        first, first_hit = get_or_compute_analysis_result(
            db, cache_key="same-analysis", compute=compute, ttl_seconds=10,
        )
        second, second_hit = get_or_compute_analysis_result(
            db, cache_key="same-analysis", compute=compute, ttl_seconds=10,
        )
        assert first_hit is False
        assert second_hit is True
        assert first == second
        assert calls["count"] == 1

        row = db.get(SharedAnalysisCacheEntry, __import__("hashlib").sha256(b"same-analysis").hexdigest())
        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.add(row)
        db.commit()

        third, third_hit = get_or_compute_analysis_result(
            db, cache_key="same-analysis", compute=compute, ttl_seconds=10,
        )
        assert third_hit is False
        assert calls["count"] == 2
        assert third == first
    engine.dispose()


def test_concurrent_callers_share_one_cold_computation():
    engine = make_engine()
    with Session(engine) as db:
        user_rows = []
        # Keep metadata initialized before the worker threads open their sessions.
        db.commit()

    calls = {"count": 0}
    guard = threading.Lock()

    def compute():
        with guard:
            calls["count"] += 1
        time.sleep(0.05)
        return {"result": "shared"}

    def request(_):
        with Session(engine) as db:
            return get_or_compute_analysis_result(
                db, cache_key="concurrent-analysis", compute=compute, ttl_seconds=10,
            )

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(request, range(4)))

    assert calls["count"] == 1
    assert sum(1 for _payload, hit in results if not hit) == 1
    assert sum(1 for _payload, hit in results if hit) == 3
    engine.dispose()


def test_shared_result_cache_skips_non_json_payload_without_failing_analysis():
    engine = make_engine()
    with Session(engine) as db:
        payload, hit = get_or_compute_analysis_result(
            db,
            cache_key="unsupported-payload",
            compute=lambda: {"value": object()},
            ttl_seconds=10,
        )
    assert hit is False
    assert "value" in payload
    engine.dispose()



def test_nightly_cache_cleanup_removes_expired_rows_only():
    from datetime import datetime, timedelta, timezone
    from api.models import SharedAnalysisCacheEntry
    from services.shared_analysis_cache import cleanup_expired_shared_analysis_cache

    engine = make_engine()
    now = datetime(2026, 12, 21, 3, 20, tzinfo=timezone.utc)
    with Session(engine) as db:
        db.add_all([
            SharedAnalysisCacheEntry(
                cache_key="a" * 64, payload_json="{}", expires_at=now - timedelta(seconds=1),
                updated_at=now - timedelta(minutes=1),
            ),
            SharedAnalysisCacheEntry(
                cache_key="b" * 64, payload_json="{}", expires_at=now + timedelta(seconds=30),
                updated_at=now,
            ),
        ])
        db.commit()
        removed = cleanup_expired_shared_analysis_cache(db, now=now)
        db.commit()
        assert removed == 1
        assert db.get(SharedAnalysisCacheEntry, "a" * 64) is None
        assert db.get(SharedAnalysisCacheEntry, "b" * 64) is not None
    engine.dispose()
