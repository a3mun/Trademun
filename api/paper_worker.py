"""Standalone Paper-only position worker.

The API process owns schema creation and migrations. This process only validates
and uses the already-initialized database; it never creates or migrates schema.
"""
from __future__ import annotations

import logging
import os
import signal
import threading
from datetime import datetime, timezone
from functools import lru_cache

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.interval import IntervalTrigger
from dotenv import load_dotenv
from sqlalchemy import bindparam, create_engine, inspect, text
from sqlmodel import Session

load_dotenv()

logger = logging.getLogger(__name__)
WORKER_ENV = "TRADING_BOT_PAPER_POSITION_WORKER_ENABLED"
SESSION_SCOPE_ENV = "TRADING_BOT_PAPER_WORKER_SESSION_IDS"
ALLOW_ALL_SESSIONS_ENV = "TRADING_BOT_PAPER_WORKER_ALLOW_ALL_SESSIONS"
AUTO_ENTRY_WORKER_ENV = "TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED"

_ws_thread = None
_ws_lock = threading.Lock()

_REQUIRED_COLUMNS = {
    "trading_bot_paper_sessions": {
        "id", "user_id", "provider", "status", "config_json",
        "current_equity", "updated_at",
    },
    "trading_bot_paper_positions": {
        "id", "user_id", "session_id", "symbol", "timeframe", "side",
        "status", "state_json", "opened_at", "updated_at", "closed_at",
    },
    "trading_bot_paper_events": {
        "id", "user_id", "session_id", "position_id", "event_key",
        "event_type", "payload_json", "created_at",
    },
    "trading_bot_paper_fills": {
        "id", "user_id", "session_id", "position_id", "event_key",
        "reason", "price", "quantity", "fee", "slippage", "created_at",
    },
}


class WorkerDatabaseError(RuntimeError):
    """The configured database is not ready for the Paper worker."""


def _ensure_nobitex_ws_thread() -> bool:
    """Ensure the Nobitex WebSocket background thread is running."""
    global _ws_thread
    with _ws_lock:
        if _ws_thread is None or not _ws_thread.is_alive():
            try:
                from core.nobitex_ws import start_nobitex_ws_background_thread

                ws_thread = start_nobitex_ws_background_thread()
                if ws_thread is None or not ws_thread.is_alive():
                    raise RuntimeError(
                        "Nobitex WebSocket background thread is not alive"
                    )
                _ws_thread = ws_thread
                return True
            except Exception:
                logger.exception(
                    "[NobitexWS] Paper quote feed unavailable; supervision will retry"
                )
                return False
        return True


def configured_session_ids() -> set[int] | None:
    """Return an optional fail-closed allowlist for Paper worker sessions."""
    raw = os.getenv(SESSION_SCOPE_ENV)
    if raw is None:
        return None
    values = [part.strip() for part in raw.split(",")]
    if not values or any(not part.isdecimal() or int(part) <= 0 for part in values):
        raise ValueError(f"invalid_{SESSION_SCOPE_ENV.lower()}")
    session_ids = {int(part) for part in values}
    if len(session_ids) != len(values):
        raise ValueError(f"duplicate_{SESSION_SCOPE_ENV.lower()}")
    return session_ids


def worker_enabled(value: str | None = None) -> bool:
    raw = os.getenv(WORKER_ENV, "false") if value is None else value
    return str(raw).strip().lower() in {"1", "true", "yes", "on"}


def allow_all_sessions_enabled() -> bool:
    raw = os.getenv(ALLOW_ALL_SESSIONS_ENV, "false")
    return str(raw).strip().lower() in {"1", "true", "yes", "on"}


def auto_entry_worker_enabled() -> bool:
    """Require an explicit deployment-level opt-in before scheduling new entries."""
    raw = os.getenv(AUTO_ENTRY_WORKER_ENV, "false")
    return str(raw).strip().lower() in {"1", "true", "yes", "on"}



@lru_cache(maxsize=1)
def get_worker_engine():
    """Create the same configured DB connection without importing api.database.

    api.database performs DDL as an import-time side effect. The API startup is
    responsible for init_db/migrations; a worker must never perform either.
    """
    from api.config import settings

    database_url = str(settings.DATABASE_URL or "").strip()
    if not database_url:
        raise WorkerDatabaseError("paper_worker_database_url_missing")
    if database_url.startswith("sqlite"):
        return create_engine(
            database_url,
            connect_args={"check_same_thread": False},
            echo=False,
        )
    return create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_timeout=10,
        pool_recycle=1800,
        echo=False,
    )


def _clear_worker_engine_cache() -> None:
    clear_cache = getattr(get_worker_engine, "cache_clear", None)
    if callable(clear_cache):
        clear_cache()


def validate_worker_database(engine, session_ids: set[int] | None = None) -> None:
    """Read-only preflight: verify schema and any explicitly allowed sessions."""
    try:
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        missing_tables = sorted(set(_REQUIRED_COLUMNS) - tables)
        if missing_tables:
            raise WorkerDatabaseError(
                "paper_worker_schema_missing_tables:" + ",".join(missing_tables)
            )
        missing_columns = []
        for table, required in _REQUIRED_COLUMNS.items():
            present = {column["name"] for column in inspector.get_columns(table)}
            missing_columns.extend(
                f"{table}.{column}" for column in sorted(required - present)
            )
        if missing_columns:
            raise WorkerDatabaseError(
                "paper_worker_schema_missing_columns:" + ",".join(missing_columns)
            )
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            if session_ids is not None:
                rows = connection.execute(
                    text(
                        "SELECT id, provider, status FROM trading_bot_paper_sessions "
                        "WHERE id IN :session_ids"
                    ).bindparams(bindparam("session_ids", expanding=True)),
                    {"session_ids": sorted(session_ids)},
                ).fetchall()
                actual = {
                    int(row[0])
                    for row in rows
                    if str(row[1]).lower() == "nobitex"
                    and str(row[2]).lower() == "active"
                }
                if actual != session_ids:
                    raise WorkerDatabaseError(
                        "paper_worker_session_scope_not_active_nobitex"
                    )
    except WorkerDatabaseError:
        raise
    except Exception as exc:
        raise WorkerDatabaseError(
            f"paper_worker_database_preflight_failed:{type(exc).__name__}"
        ) from exc


def run_paper_position_cycle() -> dict[str, int]:
    """Run one bounded cycle; no market scans or live exchange order calls."""
    from services.trading_bot_paper_worker import process_open_paper_positions

    with Session(get_worker_engine()) as db:
        stats = process_open_paper_positions(
            db, max_sessions=50, max_positions_per_session=100,
            session_ids=configured_session_ids(),
        )
    logger.info("[PaperWorker] cycle complete: %s", stats)
    return stats


def run_paper_quote_exit_cycle() -> dict[str, int]:
    """Run one quote/depth-based Paper exit cycle using the local WS cache."""
    from services.trading_bot_paper_worker import process_nobitex_quote_exits

    _ensure_nobitex_ws_thread()
    with Session(get_worker_engine()) as db:
        stats = process_nobitex_quote_exits(
            db, max_sessions=20, max_positions_per_session=10,
            session_ids=configured_session_ids(),
        )
    if int(stats.get("errors") or 0) or int(stats.get("fills") or 0):
        level = logging.WARNING if int(stats.get("errors") or 0) else logging.INFO
        logger.log(level, "[PaperQuoteWorker] cycle complete: %s", stats)
    return stats


def run_paper_auto_entry_cycle() -> dict[str, int]:
    """Run one bounded cycle for explicitly opted-in Paper sessions."""
    from services.trading_bot_paper_auto_worker import process_paper_auto_entries

    with Session(get_worker_engine()) as db:
        stats = process_paper_auto_entries(
            db, max_sessions=20, session_ids=configured_session_ids()
        )
    logger.info("[PaperAutoEntry] cycle complete: %s", stats)
    return stats


def _handle_paper_worker_sigterm(signum, _frame):
    """Route container SIGTERM through the worker's cleanup path."""
    raise SystemExit(128 + int(signum))


def main() -> None:
    position_enabled = worker_enabled()
    try:
        session_ids = configured_session_ids()
    except ValueError as exc:
        logger.error("[PaperWorker] %s", exc)
        raise SystemExit(4) from exc
    if not position_enabled:
        logger.error(
            "[PaperWorker] position manager must be enabled with %s=true",
            WORKER_ENV,
        )
        raise SystemExit(2)
    if session_ids is None and not allow_all_sessions_enabled():
        logger.error(
            "[PaperWorker] refusing unrestricted session access; configure "
            "TRADING_BOT_PAPER_WORKER_SESSION_IDS or explicitly allow all sessions"
        )
        raise SystemExit(7)

    try:
        engine = get_worker_engine()
        validate_worker_database(engine, session_ids=session_ids)
    except WorkerDatabaseError as exc:
        logger.error("[PaperWorker] database preflight failed: %s", exc)
        raise SystemExit(6) from exc
    except Exception as exc:
        logger.exception(
            "[PaperWorker] database initialization failed; worker will not start"
        )
        raise SystemExit(6) from exc

    # Match the production scheduler: candle-based management remains active
    # if the public quote feed is unavailable; quote exit supervision retries
    # starting the WS background thread on each cycle until it recovers.
    quote_feed_started = _ensure_nobitex_ws_thread()

    scheduler = BlockingScheduler(timezone="UTC")
    scheduler.add_job(
        run_paper_position_cycle,
        IntervalTrigger(minutes=1),
        id="trading_bot_paper_position_manager",
        next_run_time=datetime.now(timezone.utc),
        max_instances=1,
        coalesce=True,
        misfire_grace_time=30,
    )
    if not quote_feed_started:
        logger.warning(
            "[PaperQuoteWorker] Nobitex feed unavailable at startup; "
            "scheduling quote exit manager anyway so supervision will retry"
        )
    scheduler.add_job(
        run_paper_quote_exit_cycle,
        IntervalTrigger(seconds=2),
        id="trading_bot_paper_quote_exit_manager",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=5,
    )
    auto_entry_enabled = auto_entry_worker_enabled()
    if auto_entry_enabled:
        scheduler.add_job(
            run_paper_auto_entry_cycle,
            IntervalTrigger(minutes=5),
            id="trading_bot_paper_auto_entry",
            next_run_time=datetime.now(timezone.utc),
            max_instances=1,
            coalesce=True,
            misfire_grace_time=60,
        )
    else:
        logger.info(
            "[PaperAutoEntry] disabled; no automatic Paper entries will be scheduled "
            "(%s=false)",
            AUTO_ENTRY_WORKER_ENV,
        )
    logger.warning(
        "[PaperWorker] standalone mode enabled: position_manager=true "
        "auto_entry_cycle=%s session_scope=%s; schema migrations disabled; "
        "no live orders or transfers",
        "scheduled" if auto_entry_enabled else "disabled",
        sorted(session_ids) if session_ids is not None else "all_active_sessions",
    )
    previous_sigterm_handler = signal.getsignal(signal.SIGTERM)
    signal.signal(signal.SIGTERM, _handle_paper_worker_sigterm)
    try:
        scheduler.start()
    finally:
        try:
            if getattr(scheduler, "running", True):
                scheduler.shutdown(wait=True)
        except Exception as exc:
            logger.warning(
                "[PaperWorker] scheduler shutdown failed: %s",
                type(exc).__name__,
                exc_info=True,
            )
        try:
            from core.nobitex_ws import stop_nobitex_ws_background_thread

            if not stop_nobitex_ws_background_thread(timeout=5.0):
                logger.warning("[PaperWorker] Nobitex WS thread did not stop cleanly")
        except Exception as exc:
            logger.warning(
                "[PaperWorker] Nobitex WS cleanup failed: %s",
                type(exc).__name__,
                exc_info=True,
            )
        engine.dispose()
        _clear_worker_engine_cache()
        signal.signal(signal.SIGTERM, previous_sigterm_handler)


if __name__ == "__main__":
    main()
