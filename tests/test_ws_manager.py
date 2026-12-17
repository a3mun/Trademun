import asyncio

from starlette.websockets import WebSocketState

from services.ws_manager import Connection


class ConcurrentSendProbe:
    def __init__(self):
        self.client_state = WebSocketState.CONNECTED
        self.active_sends = 0
        self.max_active_sends = 0
        self.messages = []

    async def send_text(self, message: str):
        self.active_sends += 1
        self.max_active_sends = max(self.max_active_sends, self.active_sends)
        try:
            await asyncio.sleep(0.005)
            self.messages.append(message)
        finally:
            self.active_sends -= 1


def test_connection_serializes_concurrent_websocket_sends():
    async def exercise():
        websocket = ConcurrentSendProbe()
        connection = Connection(ws=websocket, id="ws-test")

        results = await asyncio.gather(
            *(connection.send_json({"type": "event", "index": index}) for index in range(8))
        )

        assert results == [True] * 8
        assert websocket.max_active_sends == 1
        assert len(websocket.messages) == 8

    asyncio.run(exercise())

def test_manager_shutdown_cancels_and_awaits_shared_loops():
    from services import ws_manager as ws_manager_module

    async def exercise():
        manager = ws_manager_module.WSManager()
        stopped = []

        async def hold():
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                stopped.append(True)
                raise

        connection = Connection(ws=ConcurrentSendProbe(), id="ws-shutdown-test")
        connection_task = asyncio.create_task(hold())
        connection.quote_task = connection_task
        manager.connections[connection.id] = connection

        quote_task = asyncio.create_task(hold())
        orderbook_task = asyncio.create_task(hold())
        ws_manager_module._shared_quote_loop_task = quote_task
        ws_manager_module._shared_orderbook_loop_task = orderbook_task
        manager._loop_started = True

        await manager.shutdown()

        assert quote_task.done()
        assert orderbook_task.done()
        assert len(stopped) == 2
        assert connection_task.done()
        assert connection.closed is True
        assert connection.id not in manager.connections
        assert ws_manager_module._shared_quote_loop_task is None
        assert ws_manager_module._shared_orderbook_loop_task is None
        assert manager._loop_started is False

    asyncio.run(exercise())
