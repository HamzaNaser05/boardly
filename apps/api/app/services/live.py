"""Rules for viewing a board live (FR-RT-04, ADR 0007). The WebSocket is in app/routers/live.py."""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from redis.asyncio import Redis
from redis.asyncio.client import PubSub
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError, UnauthorizedError
from app.core.permissions import PermissionKey
from app.core.tokens import decode_access_token
from app.services.auth import get_active_user
from app.services.boards import get_board
from app.services.events import board_channel
from app.services.permissions import get_user_permissions

# How long we wait for Redis to confirm that we are listening.
SUBSCRIBE_TIMEOUT_SECONDS = 5


def user_id_from_token(token: str) -> uuid.UUID:
    """Return who the access token belongs to, or answer 401."""
    user_id = decode_access_token(token)
    if user_id is None:
        raise UnauthorizedError("Your session is invalid or has expired. Please log in again.")
    return user_id


async def check_can_view(
    session: AsyncSession, redis: Redis, user_id: uuid.UUID, board_id: uuid.UUID
) -> None:
    """Check that the user may see the board now. The same answers as for reading a board.

    401 or 403 if the account is gone or deactivated. 404 if the board does not exist or the
    user cannot see it.
    """
    user = await get_active_user(session, user_id)
    permissions = await get_user_permissions(session, redis, user.id, board_id)
    if PermissionKey.BOARD_VIEW not in permissions:
        raise NotFoundError("Board not found.")
    # A Super Admin or an Auditor has board.view on any ID, so check that the board exists.
    await get_board(session, board_id)


@asynccontextmanager
async def listen_to_board(redis: Redis, board_id: uuid.UUID) -> AsyncIterator[PubSub]:
    """Listen to the events of one board. When this starts, we are really listening.

    The connection to Redis is closed at the end of the "async with", whatever happens.
    """
    async with redis.pubsub() as pubsub:
        await pubsub.subscribe(board_channel(board_id))
        # Redis confirms with a message. Every event published after it reaches us.
        confirmation = await pubsub.get_message(timeout=SUBSCRIBE_TIMEOUT_SECONDS)
        if confirmation is None:
            raise RedisConnectionError("Redis did not confirm the subscription.")
        yield pubsub


async def next_event(pubsub: PubSub, timeout: float) -> str | None:
    """Return the next event as JSON text, or None if there is none within `timeout` seconds.

    If the connection to Redis is lost, this raises a RedisError: events may be missing then,
    so the browser must connect again and reload the board.
    """
    message = await pubsub.get_message(timeout=timeout)
    if message is None:
        return None
    text: str = message["data"].decode()
    return text
