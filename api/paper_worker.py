"""Standalone Paper-only worker for local testing.

It manages exits and, only when separately enabled, automatic paper entries.
It never submits live exchange orders or transfers funds.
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

    with Session(engine) as db:
        stats = process_open_paper_positions(
            db, max_sessions=50, max_positions_per_session=100
        )
    logger.info("[PaperWorker] cycle complete: %s", stats)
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
        "auto_entry=%s; user opt-in is still required; no live orders or transfers",
        auto_entry_enabled,
    )
    scheduler.start()


if __name__ == "__main__":
    main()
