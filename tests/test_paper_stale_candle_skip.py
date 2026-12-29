from __future__ import annotations

from pathlib import Path

PAPER_WORKER_PATH = Path(__file__).resolve().parent.parent / "services" / "trading_bot_paper_worker.py"
SCHEDULER_WORKER_PATH = Path(__file__).resolve().parent.parent / "api" / "scheduler_worker.py"


def test_latest_closed_candle_stale_remains_fail_closed_and_is_observable_skip() -> None:
    worker_source = PAPER_WORKER_PATH.read_text(encoding="utf-8")
    assert 'raise PaperWorkerError("latest_closed_candle_stale")' in worker_source
    assert '"skip_stale_closed_candles": 0,' in worker_source
    assert 'if str(exc) in {"invalid_or_stale_closed_candle", "latest_closed_candle_stale"}:' in worker_source
    assert 'stats["skip_stale_closed_candles"] += 1' in worker_source


def test_scheduler_status_allows_skip_stale_closed_candles_counter() -> None:
    scheduler_source = SCHEDULER_WORKER_PATH.read_text(encoding="utf-8")
    assert '"skip_stale_closed_candles"' in scheduler_source
