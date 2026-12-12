"""Standalone Paper-only position manager.

Run separately from the full market scanner:
    python -m api.paper_worker

It never opens positions or submits exchange orders. New paper entries require
an explicit user action in the dashboard; this process only manages exits.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.interval import IntervalTrigger

logger = logging.getLogger(__name__)
WORKER_ENV = "TRADING_BOT_PAPER_POSITION_WORKER_ENABLED"


def worker_enabled(value: str | None = None) -> bool:
    raw = os.getenv(WORKER_ENV, "false") if value is None else value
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


def main() -> None:
    if not worker_enabled():
        logger.error(
            "[PaperWorker] disabled; set %s=true only in the environment "
            "where paper positions should be managed",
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
    logger.warning(
        "[PaperWorker] standalone mode enabled: manages existing paper positions "
        "only; no automatic entries, no live orders, no transfers"
    )
    scheduler.start()


if __name__ == "__main__":
    main()
