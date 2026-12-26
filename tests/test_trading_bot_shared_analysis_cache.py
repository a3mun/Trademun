from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import threading
import time

from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from api.models import TradingBotPaperEvent, TradingBotPaperSession, User
from services.trading_bot_shared_analysis_cache import (
    get_or_compute_shared_analysis,
    shared_analysis_cache_key,
)


def make_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return engine


def test_shared_analysis_cache_is_reused_across_users_and_sessions():
    engine = make_db()
    with Session(engine) as db:
        first_user = User(phone="09120000001")
        second_user = User(phone="09120000002")
        db.add_all([first_user, second_user])
        db.commit()
        first_session = TradingBotPaperSession(
            user_id=first_user.id, initial_equity="100", current_equity="100"
        )
        second_session = TradingBotPaperSession(
            user_id=second_user.id, initial_equity="100", current_equity="100"
        )
        db.add_all([first_session, second_session])
        db.commit()

        key = shared_analysis_cache_key(
            provider="nobitex",
            market_type="futures",
            symbols=["BTCUSDT", "ETHUSDT"],
            timeframes=["۳۰ دقیقه", "۱ ساعت"],
            risk_profile="conservative",
            strategy="swing",
        )
        payload, cached = get_or_compute_shared_analysis(
            db,
            user_id=first_user.id,
            session_id=first_session.id,
            cache_key=key,
            compute=lambda: {"candidates": [{"market_symbol": "BTCUSDT"}]},
        )
        assert cached is False
        assert payload["candidates"][0]["market_symbol"] == "BTCUSDT"

        second_payload, second_cached = get_or_compute_shared_analysis(
            db,
            user_id=second_user.id,
            session_id=second_session.id,
            cache_key=key,
            compute=lambda: (_ for _ in ()).throw(AssertionError("cache should be shared")),
        )
        assert second_cached is True
        assert second_payload == payload

        # The shared cache record is a public market-analysis artifact, not a
        # user event or a user-specific position/permission record.
        cache_rows = db.exec(
            select(TradingBotPaperEvent).where(
                TradingBotPaperEvent.event_type == "opportunity_shared_cache"
            )
        ).all()
        assert len(cache_rows) == 1


def test_shared_analysis_cache_key_is_order_independent_but_profile_scoped():
    base = {
        "provider": "nobitex",
        "market_type": "futures",
        "timeframes": ["۳۰ دقیقه", "۱ ساعت"],
        "risk_profile": "conservative",
        "strategy": "swing",
    }
    first = shared_analysis_cache_key(symbols=["BTCUSDT", "ETHUSDT"], **base)
    reordered = shared_analysis_cache_key(symbols=["ETHUSDT", "BTCUSDT"], **base)
    aggressive = shared_analysis_cache_key(
        symbols=["BTCUSDT", "ETHUSDT"],
        **{**base, "risk_profile": "aggressive"},
    )
    assert first == reordered
    assert first != aggressive


def test_shared_analysis_cache_recomputes_after_ttl_expiry():
    engine = make_db()
    with Session(engine) as db:
        user = User(phone="09120000003")
        db.add(user)
        db.commit()
        paper = TradingBotPaperSession(
            user_id=user.id, initial_equity="100", current_equity="100"
        )
        db.add(paper)
        db.commit()
        key = shared_analysis_cache_key(
            provider="nobitex",
            market_type="futures",
            symbols=["BTCUSDT"],
            timeframes=["۱ ساعت"],
            risk_profile="aggressive",
            strategy="swing",
        )
        get_or_compute_shared_analysis(
            db,
            user_id=user.id,
            session_id=paper.id,
            cache_key=key,
            compute=lambda: {"revision": 1},
            ttl_seconds=60,
        )
        row = db.exec(
            select(TradingBotPaperEvent).where(
                TradingBotPaperEvent.event_type == "opportunity_shared_cache"
            )
        ).one()
        row.created_at = datetime.now(timezone.utc) - timedelta(seconds=61)
        db.add(row)
        db.commit()

        payload, cached = get_or_compute_shared_analysis(
            db,
            user_id=user.id,
            session_id=paper.id,
            cache_key=key,
            compute=lambda: {"revision": 2},
            ttl_seconds=60,
        )
        assert cached is False
        assert payload == {"revision": 2}



def test_transient_analysis_errors_are_shared_briefly_then_retried():
    engine = make_db()
    with Session(engine) as db:
        user = User(phone="09120000004")
        db.add(user)
        db.commit()
        paper = TradingBotPaperSession(
            user_id=user.id, initial_equity="100", current_equity="100"
        )
        db.add(paper)
        db.commit()
        key = shared_analysis_cache_key(
            provider="nobitex",
            market_type="futures",
            symbols=["BTCUSDT"],
            timeframes=["۱۵ دقیقه", "۱ ساعت"],
            risk_profile="aggressive",
            strategy="swing",
        )
        failed_payload = {
            "candidates": [],
            "analysis_errors": [{"symbol": "BTCUSDT", "reason": "analysis_unavailable"}],
        }
        first, first_cached = get_or_compute_shared_analysis(
            db,
            user_id=user.id,
            session_id=paper.id,
            cache_key=key,
            compute=lambda: failed_payload,
            ttl_seconds=60,
        )
        assert first_cached is False
        assert first == failed_payload

        shared_failure, failure_cached = get_or_compute_shared_analysis(
            db,
            user_id=user.id,
            session_id=paper.id,
            cache_key=key,
            compute=lambda: (_ for _ in ()).throw(AssertionError("brief failure cache should be reused")),
            ttl_seconds=60,
        )
        assert failure_cached is True
        assert shared_failure == failed_payload

        row = db.exec(
            select(TradingBotPaperEvent).where(
                TradingBotPaperEvent.event_type == "opportunity_shared_cache"
            )
        ).one()
        row.created_at = datetime.now(timezone.utc) - timedelta(seconds=61)
        db.add(row)
        db.commit()

        recovered, recovered_cached = get_or_compute_shared_analysis(
            db,
            user_id=user.id,
            session_id=paper.id,
            cache_key=key,
            compute=lambda: {"candidates": [{"market_symbol": "BTCUSDT"}], "analysis_errors": []},
            ttl_seconds=60,
        )
        assert recovered_cached is False
        assert recovered["candidates"][0]["market_symbol"] == "BTCUSDT"


def test_simultaneous_users_share_one_inflight_analysis(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'shared-cache-concurrency.db'}",
        connect_args={"check_same_thread": False},
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as db:
        users = [User(phone=f"0912000010{i}") for i in range(4)]
        db.add_all(users)
        db.commit()
        sessions = [
            TradingBotPaperSession(
                user_id=user.id, initial_equity="100", current_equity="100"
            )
            for user in users
        ]
        db.add_all(sessions)
        db.commit()
        identities = [(user.id, paper.id) for user, paper in zip(users, sessions)]

    key = shared_analysis_cache_key(
        provider="nobitex",
        market_type="futures",
        symbols=["BTCUSDT", "ETHUSDT"],
        timeframes=["۳۰ دقیقه", "۱ ساعت"],
        risk_profile="aggressive",
        strategy="swing",
    )
    compute_count = 0
    compute_guard = threading.Lock()

    def compute():
        nonlocal compute_count
        with compute_guard:
            compute_count += 1
        time.sleep(0.08)
        return {"candidates": [{"market_symbol": "BTCUSDT"}]}

    def request(identity):
        with Session(engine) as db:
            return get_or_compute_shared_analysis(
                db,
                user_id=identity[0],
                session_id=identity[1],
                cache_key=key,
                compute=compute,
                ttl_seconds=60,
            )

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(request, identities))

    assert compute_count == 1
    assert sum(1 for _payload, cached in results if not cached) == 1
    assert sum(1 for _payload, cached in results if cached) == 3
    assert all(payload["candidates"][0]["market_symbol"] == "BTCUSDT" for payload, _ in results)
    engine.dispose()



def test_shared_analysis_compute_runs_without_an_open_db_transaction():
    engine = make_db()
    with Session(engine) as db:
        user = User(phone="09120000991")
        db.add(user)
        db.commit()
        paper = TradingBotPaperSession(
            user_id=user.id, initial_equity="100", current_equity="100"
        )
        db.add(paper)
        db.commit()
        key = shared_analysis_cache_key(
            provider="nobitex",
            market_type="futures",
            symbols=["BTCUSDT"],
            timeframes=["۱ ساعت"],
            risk_profile="aggressive",
            strategy="swing",
        )

        def compute():
            assert not db.in_transaction()
            return {"candidates": []}

        payload, cached = get_or_compute_shared_analysis(
            db,
            user_id=user.id,
            session_id=paper.id,
            cache_key=key,
            compute=compute,
        )

        assert cached is False
        assert payload == {"candidates": []}
        assert not db.in_transaction()
    engine.dispose()


def test_postgres_shared_lock_lease_retries_and_releases(monkeypatch):
    from services import trading_bot_shared_analysis_cache as cache_mod

    class _Dialect:
        name = "postgresql"

    class _Bind:
        dialect = _Dialect()

    class _FakeSession:
        def get_bind(self):
            return _Bind()

    attempts = []
    released = []
    def acquire(_session, cache_key, token, now):
        attempts.append((cache_key, token))
        return len(attempts) == 2
    def release(_session, cache_key, token):
        released.append((cache_key, token))

    monkeypatch.setattr(cache_mod, "_try_acquire_postgres_lease", acquire)
    monkeypatch.setattr(cache_mod, "_release_postgres_lease", release)
    monkeypatch.setattr(cache_mod.time, "sleep", lambda _seconds: None)

    with cache_mod._shared_lock(_FakeSession(), "cache-key"):
        assert len(attempts) == 2

    assert len(released) == 1
    assert released[0] == attempts[-1]
    assert cache_mod._SHARED_LOCK_LEASE_SECONDS == 600


def test_postgres_shared_lock_lease_timeout(monkeypatch):
    import pytest
    from services import trading_bot_shared_analysis_cache as cache_mod

    class _Dialect:
        name = "postgresql"

    class _Bind:
        dialect = _Dialect()

    class _FakeSession:
        def get_bind(self):
            return _Bind()

    monkeypatch.setattr(cache_mod, "_try_acquire_postgres_lease", lambda *_args: False)
    monkeypatch.setattr(cache_mod.time, "sleep", lambda _seconds: None)
    ticks = iter([0.0, 16.0])
    monkeypatch.setattr(cache_mod.time, "monotonic", lambda: next(ticks))

    with pytest.raises(TimeoutError, match="shared_analysis_lock_timeout"):
        with cache_mod._shared_lock(_FakeSession(), "cache-key"):
            pass


def test_transient_error_cache_ttl_remains_bounded():
    from services import trading_bot_shared_analysis_cache as cache_mod

    assert cache_mod._TRANSIENT_ERROR_CACHE_TTL_SECONDS == 5
    assert cache_mod._SHARED_LOCK_WAIT_TIMEOUT_SECONDS == 15.0
