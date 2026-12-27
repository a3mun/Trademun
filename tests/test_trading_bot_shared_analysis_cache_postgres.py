from concurrent.futures import ThreadPoolExecutor
import os
import threading
from datetime import datetime, timedelta, timezone
import time
from uuid import uuid4

import pytest
from sqlalchemy import delete, func, select as sa_select
from sqlmodel import Session, SQLModel, create_engine

from api.models import (
    TradingBotPaperEvent,
    TradingBotPaperFill,
    TradingBotPaperPosition,
    TradingBotPaperSession,
    User,
)
from services.trading_bot_paper_engine import open_paper_position, update_paper_position
from services.trading_bot_paper_persistence import (
    PaperPersistenceError,
    create_paper_session,
    load_user_paper_position,
    persist_paper_update,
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


def test_postgres_quote_update_rejects_stale_candle_race_and_replay():
    database_url = os.getenv("TRADING_BOT_PAPER_WORKER_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("PostgreSQL paper-worker integration URL is not configured")

    engine = create_engine(
        database_url, pool_size=4, max_overflow=0, pool_timeout=3
    )
    SQLModel.metadata.create_all(engine)
    user_id = None
    try:
        now = datetime.now(timezone.utc)
        with Session(engine) as db:
            user = User(phone=f"ci-paper-race-{uuid4().hex}")
            db.add(user)
            db.commit()
            db.refresh(user)
            user_id = user.id

            paper = create_paper_session(
                db,
                user_id=user_id,
                initial_equity="1000",
                config={
                    "mode": "paper",
                    "execution_authorized": False,
                    "paper_execution_costs": {
                        "fee_rate": "0.001",
                        "exit_slippage_rate": "0.001",
                        "renewal_fee_per_candle": "0",
                        "cost_source": "user_estimate",
                        "user_confirmed": True,
                    },
                },
            )
            position, entry_fill = open_paper_position(
                side="long",
                entry_price="100",
                quantity="1",
                stop_loss="90",
                take_profits=[("110", "0.5"), ("120", "0.5")],
                fee_rate="0.001",
            )
            initial = update_paper_position(
                position,
                candle_high="101",
                candle_low="99",
                mark_price="100",
                fee_rate="0.001",
            )
            created = persist_paper_update(
                db,
                user_id=user_id,
                session_id=paper.id,
                symbol="BTCUSDT",
                timeframe="5m",
                position=position,
                update=initial,
                entry_fill=entry_fill,
                event_key=f"postgres-race-seed:{uuid4().hex}",
                candle_timestamp=now - timedelta(minutes=10),
                cost_profile_snapshot={
                    "version": 1,
                    "fee_rate": "0.001",
                    "exit_slippage_rate": "0.001",
                    "captured_at": now.isoformat(),
                    "source": "confirmed_session_settings",
                },
            )
            position_id = created["position_id"]
            session_id = paper.id

        candle_event_key = f"postgres-candle-stop:{uuid4().hex}"
        with (
            Session(engine, expire_on_commit=False) as candle_db,
            Session(engine, expire_on_commit=False) as quote_db,
        ):
            candle_row = candle_db.get(TradingBotPaperPosition, position_id)
            quote_row = quote_db.get(TradingBotPaperPosition, position_id)
            assert candle_row is not None and quote_row is not None
            stale_quote_version = quote_row.updated_at

            candle_position = load_user_paper_position(
                candle_db,
                user_id=user_id,
                session_id=session_id,
                position_id=position_id,
            )
            quote_position = load_user_paper_position(
                quote_db,
                user_id=user_id,
                session_id=session_id,
                position_id=position_id,
            )
            candle_update = update_paper_position(
                candle_position,
                candle_high="100",
                candle_low="89",
                mark_price="89",
                fee_rate="0.001",
            )
            quote_update = update_paper_position(
                quote_position,
                candle_high="101",
                candle_low="99",
                mark_price="100",
                fee_rate="0.001",
            )
            assert candle_update.position.closed is True

            committed = persist_paper_update(
                candle_db,
                user_id=user_id,
                session_id=session_id,
                symbol="BTCUSDT",
                timeframe="5m",
                position=candle_position,
                update=candle_update,
                event_key=candle_event_key,
                candle_timestamp=now - timedelta(minutes=5),
                position_id=position_id,
                expected_updated_at=candle_row.updated_at,
                update_source="candle",
            )
            assert committed["processed"] is True

            with pytest.raises(
                PaperPersistenceError,
                match="paper_position_changed_during_update",
            ):
                persist_paper_update(
                    quote_db,
                    user_id=user_id,
                    session_id=session_id,
                    symbol="BTCUSDT",
                    timeframe="5m",
                    position=quote_position,
                    update=quote_update,
                    event_key=f"postgres-stale-quote:{uuid4().hex}",
                    candle_timestamp=now - timedelta(minutes=4),
                    position_id=position_id,
                    expected_updated_at=stale_quote_version,
                    update_source="quote",
                )
            quote_db.rollback()

        # A fresh process/session replay must be a no-op, without a second fill.
        with Session(engine) as replay_db:
            replay = persist_paper_update(
                replay_db,
                user_id=user_id,
                session_id=session_id,
                symbol="BTCUSDT",
                timeframe="5m",
                position=candle_position,
                update=candle_update,
                event_key=candle_event_key,
                candle_timestamp=now - timedelta(minutes=5),
                position_id=position_id,
                update_source="candle",
            )
            assert replay["processed"] is False

            final_position = replay_db.get(TradingBotPaperPosition, position_id)
            assert final_position is not None
            assert final_position.status == "closed"
            event_count = replay_db.exec(
                sa_select(func.count()).select_from(TradingBotPaperEvent).where(
                    TradingBotPaperEvent.user_id == user_id,
                    TradingBotPaperEvent.session_id == session_id,
                )
            ).one()
            fill_count = replay_db.exec(
                sa_select(func.count()).select_from(TradingBotPaperFill).where(
                    TradingBotPaperFill.user_id == user_id,
                    TradingBotPaperFill.session_id == session_id,
                    TradingBotPaperFill.position_id == position_id,
                )
            ).one()
            assert event_count == 2
            assert fill_count == 2
    finally:
        if user_id is not None:
            with Session(engine) as cleanup_db:
                for model in (
                    TradingBotPaperFill,
                    TradingBotPaperEvent,
                    TradingBotPaperPosition,
                    TradingBotPaperSession,
                ):
                    cleanup_db.exec(
                        delete(model).where(model.user_id == user_id)
                    )
                cleanup_db.exec(delete(User).where(User.id == user_id))
                cleanup_db.commit()
        engine.dispose()
