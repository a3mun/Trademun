from concurrent.futures import ThreadPoolExecutor
import os
import threading
import time
from uuid import uuid4

import pytest
from sqlmodel import Session, SQLModel, create_engine

from api.models import (
    TradingBotPaperSession,
    User,
)
from services.trading_bot_shared_analysis_cache import (
    get_or_compute_shared_analysis,
    shared_analysis_cache_key,
)


def test_postgres_lease_lock_coalesces_users_without_holding_compute_transactions():
    database_url = os.getenv("TRADING_BOT_SHARED_CACHE_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("PostgreSQL shared-cache integration URL is not configured")

    engine = create_engine(database_url, pool_size=2, max_overflow=0, pool_timeout=0.5)
    SQLModel.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            suffix = uuid4().hex[:10]
            users = [
                User(phone=f"ci-cache-{suffix}-{index}")
                for index in range(4)
            ]
            db.add_all(users)
            db.commit()
            sessions = [
                TradingBotPaperSession(
                    user_id=user.id,
                    initial_equity="100",
                    current_equity="100",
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
            risk_profile="conservative",
            strategy="swing",
        )
        compute_count = 0
        compute_guard = threading.Lock()

        def compute():
            nonlocal compute_count
            with compute_guard:
                compute_count += 1
            time.sleep(0.8)
            return {"candidates": [{"market_symbol": "BTCUSDT"}]}

        def request(identity):
            with Session(engine) as db:
                def compute_without_transaction():
                    assert not db.in_transaction()
                    return compute()

                return get_or_compute_shared_analysis(
                    db,
                    user_id=identity[0],
                    session_id=identity[1],
                    cache_key=key,
                    compute=compute_without_transaction,
                    ttl_seconds=60,
                )

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(request, identities))

        assert compute_count == 1
        assert sum(1 for _payload, cached in results if not cached) == 1
        assert sum(1 for _payload, cached in results if cached) == 3
        assert all(
            payload["candidates"][0]["market_symbol"] == "BTCUSDT"
            for payload, _cached in results
        )
    finally:
        SQLModel.metadata.drop_all(engine)
        engine.dispose()



def test_postgres_shared_multi_timeframe_analysis_cache_coalesces_across_connections():
    database_url = os.getenv("TRADING_BOT_SHARED_CACHE_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("PostgreSQL shared-cache integration URL is not configured")

    from hashlib import sha256
    from sqlalchemy import delete
    from api.models import SharedAnalysisCacheEntry
    from services.shared_analysis_cache import get_or_compute_analysis_result

    engine = create_engine(database_url, pool_size=8, max_overflow=4)
    SQLModel.metadata.create_all(engine)
    cache_key = f"multi-timeframe:{uuid4().hex}"
    cache_row_key = sha256(cache_key.encode("utf-8")).hexdigest()
    compute_count = 0
    compute_guard = threading.Lock()

    def compute():
        nonlocal compute_count
        with compute_guard:
            compute_count += 1
        time.sleep(0.15)
        return {"BTC-USD": {"۵ دقیقه": {"confidence": 74}}}

    def request(_):
        with Session(engine) as db:
            def compute_without_transaction():
                assert not db.in_transaction()
                return compute()

            return get_or_compute_analysis_result(
                db,
                cache_key=cache_key,
                compute=compute_without_transaction,
                ttl_seconds=10,
            )

    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(request, range(4)))

        assert compute_count == 1
        assert sum(1 for _payload, cached in results if not cached) == 1
        assert sum(1 for _payload, cached in results if cached) == 3
        assert all(payload["BTC-USD"]["۵ دقیقه"]["confidence"] == 74 for payload, _ in results)
    finally:
        with Session(engine) as db:
            db.execute(
                delete(SharedAnalysisCacheEntry).where(
                    SharedAnalysisCacheEntry.cache_key == cache_row_key
                )
            )
            db.commit()
        engine.dispose()

