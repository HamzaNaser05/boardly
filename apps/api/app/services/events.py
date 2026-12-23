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
from app.repositories import board_view_cache
from app.schemas.event import BoardEvent

logger = logging.getLogger("app.events")

CHANNEL_PREFIX = "board_events:"

# The whole board (services/board_view.py) does not have the comments, so its copy stays right.
COMMENT_EVENTS = frozenset(
    {
        ActivityEvent.COMMENT_CREATED,
        ActivityEvent.COMMENT_UPDATED,
        ActivityEvent.COMMENT_DELETED,
    }
)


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
    """Send one event to everyone viewing the board, and forget our saved copy of the board.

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
        # Before the event: whoever gets it loads the board again at once (ADR 0016).
        if event not in COMMENT_EVENTS:
            await board_view_cache.raise_versions(redis, [board_id])
        await redis.publish(board_channel(board_id), message.model_dump_json())
    except RedisError:
        logger.exception(
            "event not published", extra={"data": {"event": event, "board_id": str(board_id)}}
        )
