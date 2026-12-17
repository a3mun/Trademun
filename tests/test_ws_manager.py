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
