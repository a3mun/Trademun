import asyncio
import threading
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from api import analysis_limiter


def test_cancelled_request_keeps_analysis_slot_until_thread_finishes(monkeypatch):
    started = threading.Event()
    release = threading.Event()
    app = SimpleNamespace(state=SimpleNamespace())
    request = SimpleNamespace(app=app)
    app.state.analysis_semaphore = asyncio.Semaphore(1)
    monkeypatch.setattr(analysis_limiter, "ANALYSIS_QUEUE_TIMEOUT_SECONDS", 0.05)

    def blocking_analysis():
        started.set()
        release.wait(timeout=5)
        return "finished"

    async def exercise():
        task = asyncio.create_task(analysis_limiter.run_analysis(request, blocking_analysis))
        assert await asyncio.to_thread(started.wait, 2)
        semaphore = app.state.analysis_semaphore
        assert semaphore._value == 0

        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert semaphore._value == 0

        with pytest.raises(HTTPException) as error:
            await analysis_limiter.run_analysis(request, lambda: "should not start")
        assert error.value.status_code == 503

        release.set()
        for _ in range(50):
            if semaphore._value == 1:
                break
            await asyncio.sleep(0.01)
        assert semaphore._value == 1

    asyncio.run(exercise())
