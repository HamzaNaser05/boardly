"""The WebSocket that shows a board live (FR-RT-04, NFR-RT-03, ADR 0007).

A WebSocket is a connection that stays open, so the server can send a message at any time.
This one only sends: changes are still made with the normal endpoints.

1. The browser connects and sends {"token": "<access token>"}.
2. We check the token and the permission, start listening to Redis, and send
   {"type": "ready"}. The browser loads the board after that, so it misses nothing.
3. We forward every event of the board, and send {"type": "ping"} from time to time.
"""

import asyncio
import logging
import time
import uuid
from collections.abc import Coroutine
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
from pydantic import ValidationError
from redis.asyncio import Redis
from redis.asyncio.client import PubSub
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import SessionFactoryDep
from app.core.errors import AppError, NotFoundError, UnauthorizedError
from app.core.events import ActivityEvent
from app.core.redis import RedisDep
from app.schemas.event import BoardEvent, LiveControl, LiveLogin
from app.services.live import check_can_view, listen_to_board, next_event, user_id_from_token

logger = logging.getLogger("app.live")

router = APIRouter(tags=["live"])

# How long the browser has to send its token.
LOGIN_TIMEOUT_SECONDS = 10
# How often we send a ping and check the permission again (NFR-RT-03: 25 to 30 seconds).
PING_INTERVAL_SECONDS = 25

# Codes from 4000 to 4999 are free for apps to use. Ours are 4000 + the HTTP status that a
# normal endpoint would answer: 4401, 4403 or 4404.
CLOSE_CODE_BASE = 4000


@router.websocket("/boards/{board_id}/ws")
async def view_board_live(
    websocket: WebSocket,
    board_id: uuid.UUID,
    session_factory: SessionFactoryDep,
    redis: RedisDep,
) -> None:
    """Send the events of a board to one browser, until one side closes the connection."""
    # A WebSocket must be accepted before the first message can be read. Nothing about the
    # board is sent before the check.
    await websocket.accept()
    try:
        user_id = user_id_from_token(await read_token(websocket))
        async with session_factory() as session:
            await check_can_view(session, redis, user_id, board_id)
        async with listen_to_board(redis, board_id) as pubsub:
            await websocket.send_text(LiveControl(type="ready").model_dump_json())
            await run_until_disconnect(
                websocket, send_events(websocket, pubsub, session_factory, redis, user_id, board_id)
            )
    except WebSocketDisconnect:
        # The user closed the page, or the connection was lost. Nobody is left to answer.
        pass
    except AppError as error:
        await websocket.close(CLOSE_CODE_BASE + error.status_code, error.code)
    except RedisError:
        logger.exception("live connection lost Redis")
        # "Something went wrong here, try again": the browser reconnects and loads the board.
        await websocket.close(status.WS_1011_INTERNAL_ERROR)


async def read_token(websocket: WebSocket) -> str:
    """Read the first message. Anything else than a token in time is a 401."""
    try:
        async with asyncio.timeout(LOGIN_TIMEOUT_SECONDS):
            text = await websocket.receive_text()
        return LiveLogin.model_validate_json(text).token
    except (TimeoutError, KeyError, ValidationError) as error:
        # KeyError: the message was not text.
        raise UnauthorizedError("Please log in.") from error


async def send_events(
    websocket: WebSocket,
    pubsub: PubSub,
    session_factory: async_sessionmaker[AsyncSession],
    redis: Redis,
    user_id: uuid.UUID,
    board_id: uuid.UUID,
) -> None:
    """Forward the events, with a ping and a new permission check at every interval.

    It only ends with an error: the user lost access, the board is gone, or Redis failed.
    """
    next_ping = time.monotonic() + PING_INTERVAL_SECONDS
    while True:
        text = await next_event(pubsub, timeout=max(0, next_ping - time.monotonic()))
        if text is not None:
            event = BoardEvent.model_validate_json(text)
            # This user was removed: do not wait for the next ping (FR-COL-09, FR-RT-07). We
            # ask again instead of closing, because a Super Admin can still see every board.
            if event.event == ActivityEvent.MEMBER_REMOVED and event.payload["user_id"] == str(
                user_id
            ):
                async with session_factory() as session:
                    await check_can_view(session, redis, user_id, board_id)
            await websocket.send_text(text)
            if event.event == ActivityEvent.BOARD_DELETED:
                raise NotFoundError("Board not found.")

        # Not "if text is None": on a busy board there may always be a next event, and the
        # check must still happen.
        if time.monotonic() >= next_ping:
            async with session_factory() as session:
                await check_can_view(session, redis, user_id, board_id)
            await websocket.send_text(LiveControl(type="ping").model_dump_json())
            next_ping = time.monotonic() + PING_INTERVAL_SECONDS


async def wait_for_disconnect(websocket: WebSocket) -> None:
    """Read and ignore what the browser sends. This is how we notice that it went away."""
    while (await websocket.receive())["type"] != "websocket.disconnect":
        pass


async def run_until_disconnect(websocket: WebSocket, sending: Coroutine[Any, Any, None]) -> None:
    """Send and read at the same time. When one of them ends, stop the other one."""
    tasks = [asyncio.create_task(sending), asyncio.create_task(wait_for_disconnect(websocket))]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            # Raises the error the task ended with, if there is one.
            task.result()
    finally:
        for task in tasks:
            task.cancel()
        # Wait until they have really stopped, before the connection to Redis is closed.
        await asyncio.gather(*tasks, return_exceptions=True)
