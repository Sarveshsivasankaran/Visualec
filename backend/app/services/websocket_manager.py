import asyncio

from fastapi import WebSocket


class WebSocketManager:
    def __init__(self) -> None:
        self.connections: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self.connections.add(websocket)

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self.connections.discard(websocket)

    async def broadcast(self, payload: dict) -> None:
        if not self.connections:
            return

        async def send(websocket: WebSocket) -> None:
            try:
                async with asyncio.timeout(0.25):
                    await websocket.send_json(payload)
            except Exception:
                await self.disconnect(websocket)

        await asyncio.gather(*(send(ws) for ws in list(self.connections)))
