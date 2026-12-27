from datetime import datetime, timedelta, timezone
import multiprocessing
import os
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
            ).one()[0]
            fill_count = replay_db.exec(
                sa_select(func.count()).select_from(TradingBotPaperFill).where(
                    TradingBotPaperFill.user_id == user_id,
                    TradingBotPaperFill.session_id == session_id,
                    TradingBotPaperFill.position_id == position_id,
                )
            ).one()[0]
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



def _persist_concurrent_paper_update(
    database_url,
    user_id,
    session_id,
    position_id,
    event_key,
    start_event,
    result_queue,
):
    """Load one stale snapshot, then race an independent PostgreSQL transaction."""
    engine = create_engine(
        database_url, pool_size=1, max_overflow=0, pool_timeout=10
    )
    try:
        with Session(engine, expire_on_commit=False) as db:
            row = db.get(TradingBotPaperPosition, position_id)
            if row is None:
                raise AssertionError("concurrent_test_position_missing")
            expected_updated_at = row.updated_at
            position = load_user_paper_position(
                db,
                user_id=user_id,
                session_id=session_id,
                position_id=position_id,
            )
            update = update_paper_position(
                position,
                candle_high="101",
                candle_low="99",
                mark_price="100",
                fee_rate="0.001",
            )
            result_queue.put({"status": "ready"})
            if not start_event.wait(timeout=30):
                raise TimeoutError("concurrent_test_start_timeout")
            try:
                result = persist_paper_update(
                    db,
                    user_id=user_id,
                    session_id=session_id,
                    symbol="BTCUSDT",
                    timeframe="5m",
                    position=position,
                    update=update,
                    event_key=event_key,
                    candle_timestamp=datetime.now(timezone.utc),
                    position_id=position_id,
                    expected_updated_at=expected_updated_at,
                    update_source="quote",
                )
                result_queue.put({
                    "status": "result",
                    "processed": result["processed"],
                })
            except PaperPersistenceError as exc:
                db.rollback()
                result_queue.put({"status": "error", "error": str(exc)})
    except Exception as exc:
        result_queue.put({
            "status": "crash",
            "error": f"{type(exc).__name__}:{exc}",
        })
    finally:
        engine.dispose()


@pytest.mark.parametrize("same_event_key", [True, False], ids=["duplicate-event", "stale-distinct-event"])
def test_postgres_independent_processes_serialize_position_updates(same_event_key):
    database_url = os.getenv("TRADING_BOT_PAPER_WORKER_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("PostgreSQL paper-worker integration URL is not configured")

    engine = create_engine(
        database_url, pool_size=4, max_overflow=0, pool_timeout=5
    )
    SQLModel.metadata.create_all(engine)
    user_id = None
    processes = []
    try:
        now = datetime.now(timezone.utc)
        with Session(engine) as db:
            user = User(phone=f"ci-paper-process-race-{uuid4().hex}")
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
                event_key=f"postgres-process-seed:{uuid4().hex}",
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

        context = multiprocessing.get_context("spawn")
        start_event = context.Event()
        result_queue = context.Queue()
        event_keys = (
            [f"postgres-process-duplicate:{uuid4().hex}"] * 2
            if same_event_key
            else [
                f"postgres-process-distinct-a:{uuid4().hex}",
                f"postgres-process-distinct-b:{uuid4().hex}",
            ]
        )
        for event_key in event_keys:
            process = context.Process(
                target=_persist_concurrent_paper_update,
                args=(
                    database_url,
                    user_id,
                    session_id,
                    position_id,
                    event_key,
                    start_event,
                    result_queue,
                ),
            )
            process.start()
            processes.append(process)

        try:
            ready = [result_queue.get(timeout=30) for _ in processes]
            assert all(item.get("status") == "ready" for item in ready), ready
            start_event.set()
            outcomes = [result_queue.get(timeout=30) for _ in processes]
        finally:
            start_event.set()
            for process in processes:
                process.join(timeout=30)
                if process.is_alive():
                    process.terminate()
                    process.join(timeout=5)

        assert all(process.exitcode == 0 for process in processes)
        assert all(item.get("status") != "crash" for item in outcomes), outcomes
        if same_event_key:
            assert sorted(
                (item.get("processed") for item in outcomes if item.get("status") == "result"),
                key=lambda value: value is None,
            ) == [False, True]
            assert all(item.get("status") == "result" for item in outcomes)
        else:
            assert sum(
                item.get("status") == "result" and item.get("processed") is True
                for item in outcomes
            ) == 1
            assert sum(
                item.get("status") == "error"
                and item.get("error") == "paper_position_changed_during_update"
                for item in outcomes
            ) == 1

        with Session(engine) as verify_db:
            final_position = verify_db.get(TradingBotPaperPosition, position_id)
            assert final_position is not None
            assert final_position.status == "open"
            event_count = verify_db.exec(
                sa_select(func.count()).select_from(TradingBotPaperEvent).where(
                    TradingBotPaperEvent.user_id == user_id,
                    TradingBotPaperEvent.session_id == session_id,
                )
            ).one()[0]
            fill_count = verify_db.exec(
                sa_select(func.count()).select_from(TradingBotPaperFill).where(
                    TradingBotPaperFill.user_id == user_id,
                    TradingBotPaperFill.session_id == session_id,
                    TradingBotPaperFill.position_id == position_id,
                )
            ).one()[0]
            assert event_count == 2
            assert fill_count == 1
    finally:
        for process in processes:
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)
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
