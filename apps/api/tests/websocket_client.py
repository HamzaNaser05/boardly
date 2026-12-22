"""A small WebSocket client for the tests. It calls the app directly, without a real server.

httpx cannot open WebSockets, and Starlette's own test client runs the app in another event
loop, where our database and Redis connections do not work (see conftest.py).

A server and an app talk about a WebSocket with small dictionaries (the ASGI standard). This
client puts the browser's messages in one queue, and reads the app's messages from another.
"""

import asyncio
import json
from collections.abc import AsyncIterator, MutableMapping
from contextlib import asynccontextmanager
from typing import Any

from app.main import app

Message = MutableMapping[str, Any]

# Long enough for a slow computer. A test that waits this long has failed.
TIMEOUT_SECONDS = 5


class WebSocketClient:
    def __init__(self) -> None:
        self.to_app: asyncio.Queue[Message] = asyncio.Queue()
        self.from_app: asyncio.Queue[Message] = asyncio.Queue()

    async def send(self, data: object) -> None:
        await self.to_app.put({"type": "websocket.receive", "text": json.dumps(data)})

    async def next_message(self, expected_type: str) -> Message:
        message = await asyncio.wait_for(self.from_app.get(), TIMEOUT_SECONDS)
        assert message["type"] == expected_type, message
        return message

    async def receive(self) -> dict[str, Any]:
        """The next message from the app."""
        data: dict[str, Any] = json.loads((await self.next_message("websocket.send"))["text"])
        return data

    async def closed_with(self) -> tuple[int, str]:
        """Wait until the app closes the connection. Returns the code and the reason."""
        message = await self.next_message("websocket.close")
        return message["code"], message["reason"]

    async def disconnect(self) -> None:
        await self.to_app.put({"type": "websocket.disconnect", "code": 1001})


@asynccontextmanager
async def open_websocket(path: str) -> AsyncIterator[WebSocketClient]:
    """Connect to the app. At the end, disconnect and check that the app stopped too."""
    client = WebSocketClient()
    scope = {
        "type": "websocket",
        "path": path,
        "raw_path": path.encode(),
        "root_path": "",
        "scheme": "ws",
        "query_string": b"",
        "headers": [],
        "subprotocols": [],
        "client": ("test", 1),
        "server": ("test", 80),
    }
    await client.to_app.put({"type": "websocket.connect"})
    running = asyncio.create_task(app(scope, client.to_app.get, client.from_app.put))
    try:
        yield client
    finally:
        await client.disconnect()
        # Raises the error if the app crashed, or if it did not stop.
        await asyncio.wait_for(running, TIMEOUT_SECONDS)
