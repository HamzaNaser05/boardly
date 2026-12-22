"""Tells everyone viewing a board that it changed (FR-RT-04, ADR 0007).

We publish the event to Redis, on a channel of its own for each board. Every API container
listens there and passes it on to its own browsers. So it does not matter which container
saved the change (NFR-RT-02).

Call `publish_event` AFTER the commit. Before it, the save could still fail, and people would
see a change that never happened.
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.events import ActivityEvent
from app.schemas.event import BoardEvent

logger = logging.getLogger("app.events")

CHANNEL_PREFIX = "board_events:"


def board_channel(board_id: uuid.UUID) -> str:
    """The name of the Redis channel of one board."""
    return CHANNEL_PREFIX + str(board_id)


async def publish_event(
    redis: Redis,
    event: ActivityEvent,
    *,
    board_id: uuid.UUID,
    actor_id: uuid.UUID,
    payload: dict[str, Any],
) -> None:
    """Send one event to everyone viewing the board.

    It never fails the request: the change is already saved, so an error answer would be
    wrong. The others then see the change the next time they load the board.
    """
    message = BoardEvent(
        event=event,
        board_id=board_id,
        actor_id=actor_id,
        created_at=datetime.now(UTC),
        payload=payload,
    )
    try:
        await redis.publish(board_channel(board_id), message.model_dump_json())
    except RedisError:
        logger.exception(
            "event not published", extra={"data": {"event": event, "board_id": str(board_id)}}
        )
