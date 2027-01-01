import asyncio

from api import main
from core import bitpin_ws, forex_ws, nobitex_ws, tabdeal_ws, wallex_ws
from services import analyzer_service


def test_lifespan_cancels_and_awaits_background_tasks(monkeypatch):
    monkeypatch.setattr(main, "init_db", lambda: None)
    monkeypatch.setattr(main, "migrate_db", lambda: None)
    monkeypatch.setattr(analyzer_service, "prewarm_cache", lambda: None)

    cancelled = []

    async def wait_until_cancelled():
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.append(True)
            raise

    def start_waiter():
        return asyncio.create_task(wait_until_cancelled())

    for module, name in (
        (tabdeal_ws, "start_tabdeal_ws"),
        (nobitex_ws, "start_nobitex_ws"),
        (bitpin_ws, "start_bitpin_ws"),
        (wallex_ws, "start_wallex_ws"),
        (forex_ws, "start_forex_ws"),
    ):
        monkeypatch.setattr(module, name, start_waiter)

    async def exercise_lifespan():
        async with main.lifespan(main.app):
            await asyncio.sleep(0)
            tasks = list(main.app.state.background_tasks)
            assert len(tasks) == 7  # cache prewarm + RSS monitor + five WebSocket loops
            assert any(task.get_name() == "trademun-api-rss-monitor" for task in tasks)

        assert all(task.done() for task in tasks)
        assert len(cancelled) == 5
        assert main.app.state.background_tasks == []

    asyncio.run(exercise_lifespan())
