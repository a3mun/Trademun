"""Standalone Paper-only worker for local testing.

It manages candle-based and live quote/depth exits and, only when separately enabled,
automatic paper entries. It never submits live exchange orders or transfers funds.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.interval import IntervalTrigger
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)
WORKER_ENV = "TRADING_BOT_PAPER_POSITION_WORKER_ENABLED"
AUTO_ENTRY_WORKER_ENV = "TRADING_BOT_PAPER_AUTO_ENTRY_WORKER_ENABLED"
SESSION_SCOPE_ENV = "TRADING_BOT_PAPER_WORKER_SESSION_IDS"


def configured_session_ids() -> set[int] | None:
    """Return an optional fail-closed allowlist for paper worker sessions."""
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


def auto_entry_worker_enabled() -> bool:
    raw = os.getenv(AUTO_ENTRY_WORKER_ENV, "false")
    return str(raw).strip().lower() in {"1", "true", "yes", "on"}


def run_paper_position_cycle() -> dict[str, int]:
    """Run one bounded cycle; no market scans or live exchange order calls."""
    from sqlmodel import Session
    from api.database import engine
    from services.trading_bot_paper_worker import process_open_paper_positions

    session_ids = configured_session_ids()
    with Session(engine) as db:
        stats = process_open_paper_positions(
            db, max_sessions=50, max_positions_per_session=100,
            session_ids=session_ids,
        )
    logger.info("[PaperWorker] cycle complete: %s", stats)
    return stats


def run_paper_quote_exit_cycle() -> dict[str, int]:
    """Run one quote/depth-based Paper exit cycle using the local WS cache."""
    from sqlmodel import Session
    from api.database import engine
    from services.trading_bot_paper_worker import process_nobitex_quote_exits

    session_ids = configured_session_ids()
    with Session(engine) as db:
        stats = process_nobitex_quote_exits(
            db, max_sessions=20, max_positions_per_session=10,
            session_ids=session_ids,
        )
    if int(stats.get("errors") or 0) or int(stats.get("fills") or 0):
        level = logging.WARNING if int(stats.get("errors") or 0) else logging.INFO
        logger.log(level, "[PaperQuoteWorker] cycle complete: %s", stats)
    return stats



def run_paper_auto_entry_cycle() -> dict[str, int]:
    """Run one bounded cycle for explicitly opted-in paper sessions."""
    from sqlmodel import Session
    from api.database import engine
    from services.trading_bot_paper_auto_worker import process_paper_auto_entries

    with Session(engine) as db:
        stats = process_paper_auto_entries(db, max_sessions=20)
    logger.info("[PaperAutoEntry] cycle complete: %s", stats)
    return stats
def main() -> None:
    position_enabled = worker_enabled()
    auto_entry_enabled = auto_entry_worker_enabled()
    try:
        session_ids = configured_session_ids()
    except ValueError as exc:
        logger.error("[PaperWorker] %s", exc)
        raise SystemExit(4) from exc
    if session_ids is not None and auto_entry_enabled:
        logger.error(
            "[PaperWorker] automatic entry is incompatible with an explicit session-exit scope"
        )
        raise SystemExit(5)
    if not position_enabled:
        logger.error(
            "[PaperWorker] position manager must be enabled with %s=true",
            WORKER_ENV,
        )
        raise SystemExit(2)

    from api.database import init_db

    init_db()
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
    # The quote manager is required for intrabar stop/target checks. It uses
    # this worker process's own public Nobitex WebSocket cache.
    try:
        from core.nobitex_ws import start_nobitex_ws_background_thread

        ws_thread = start_nobitex_ws_background_thread()
        if ws_thread is None or not ws_thread.is_alive():
            raise RuntimeError("Nobitex WebSocket background thread is not alive")
    except Exception as exc:
        logger.exception("[NobitexWS] Paper worker feed startup failed; quote exits will not be scheduled")
        raise SystemExit(3) from exc

    scheduler.add_job(
        run_paper_quote_exit_cycle,
        IntervalTrigger(seconds=2),
        id="trading_bot_paper_quote_exit_manager",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=5,
    )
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
    logger.warning(
        "[PaperWorker] standalone mode enabled: position_manager=true "
        "auto_entry=%s session_scope=%s; no live orders or transfers",
        auto_entry_enabled,
        sorted(session_ids) if session_ids is not None else "all_active_sessions",
    )
    scheduler.start()


if __name__ == "__main__":
    main()
