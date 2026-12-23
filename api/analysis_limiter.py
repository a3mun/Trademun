"""Process-wide admission control for CPU/network-heavy synchronous analysis work.

The API container runs one Uvicorn worker. A single app-state semaphore therefore
caps expensive analysis across /analyze, /scan and multi-stream requests.
"""
from __future__ import annotations

import asyncio
import time
from typing import Any, Callable

from fastapi import HTTPException, Request
from fastapi.concurrency import run_in_threadpool

ANALYSIS_MAX_CONCURRENT = 3
ANALYSIS_QUEUE_TIMEOUT_SECONDS = 10.0


def _get_semaphore(request: Request) -> asyncio.Semaphore:
    semaphore = getattr(request.app.state, "analysis_semaphore", None)
    if semaphore is None:
        semaphore = asyncio.Semaphore(ANALYSIS_MAX_CONCURRENT)
        request.app.state.analysis_semaphore = semaphore
    return semaphore


async def run_analysis(
    request: Request,
    function: Callable[..., Any],
    /,
    *args: Any,
    queue_timeout_seconds: float | None = None,
    start_deadline_monotonic: float | None = None,
    **kwargs: Any,
) -> Any:
    """Run under one shared limit; cancellation does not free a live worker-thread slot."""
    semaphore = _get_semaphore(request)
    queue_timeout = (
        ANALYSIS_QUEUE_TIMEOUT_SECONDS
        if queue_timeout_seconds is None
        else max(0.0, float(queue_timeout_seconds))
    )
    try:
        await asyncio.wait_for(semaphore.acquire(), timeout=queue_timeout)
    except asyncio.TimeoutError as exc:
        if start_deadline_monotonic is not None and time.monotonic() >= start_deadline_monotonic:
            return None
        raise HTTPException(
            status_code=503,
            detail="ظرفیت تحلیل در حال حاضر تکمیل است؛ کمی بعد دوباره تلاش کنید.",
            headers={"Retry-After": "5"},
        ) from exc

    if start_deadline_monotonic is not None and time.monotonic() >= start_deadline_monotonic:
        semaphore.release()
        return None

    try:
        worker = asyncio.create_task(run_in_threadpool(function, *args, **kwargs))
    except BaseException:
        semaphore.release()
        raise

    def release_after_worker_finishes(task: asyncio.Task) -> None:
        if not task.cancelled():
            task.exception()
        semaphore.release()

    worker.add_done_callback(release_after_worker_finishes)
    return await asyncio.shield(worker)
