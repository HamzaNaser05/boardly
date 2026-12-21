"""Redis storage for what a user is allowed to do (NFR-SEC-06).

Not a table: it is only a shortcut, so most requests do not have to ask PostgreSQL. If
Redis is flushed, the answers are simply worked out again from the database.

One Redis "hash" (a small dictionary stored under one key) for every user:

    key   user_permissions:<user id>
    field "system" (only the system groups) or a board ID (system groups + that board's group)
    value the permission keys, as JSON text, e.g. ["board.view", "card.create"]

One key per user means one DELETE forgets everything we know about that user.
"""

import json
import uuid
from datetime import timedelta

from redis.asyncio import Redis

KEY_PREFIX = "user_permissions:"
SYSTEM_FIELD = "system"

# Safety net. Normally the cache is cleared the moment something changes. If that ever
# fails (for example Redis was down at that moment), a wrong answer lives 10 minutes at most.
CACHE_LIFETIME = timedelta(minutes=10)


def _key(user_id: uuid.UUID) -> str:
    return KEY_PREFIX + str(user_id)


def _field(board_id: uuid.UUID | None) -> str:
    return SYSTEM_FIELD if board_id is None else str(board_id)


async def get_cached(
    redis: Redis, user_id: uuid.UUID, board_id: uuid.UUID | None
) -> list[str] | None:
    """The saved permission keys, or None if nothing is saved. An empty list is a real answer."""
    value = await redis.hget(_key(user_id), _field(board_id))
    if value is None:
        return None
    return list(json.loads(value))


async def save(
    redis: Redis, user_id: uuid.UUID, board_id: uuid.UUID | None, keys: set[str]
) -> None:
    key = _key(user_id)
    await redis.hset(key, _field(board_id), json.dumps(sorted(keys)))
    await redis.expire(key, int(CACHE_LIFETIME.total_seconds()))


async def delete_for_users(redis: Redis, user_ids: list[uuid.UUID]) -> None:
    """Forget everything saved for these users (all boards at once)."""
    if user_ids:
        await redis.delete(*(_key(user_id) for user_id in user_ids))


async def delete_all(redis: Redis) -> None:
    """Forget everything saved for every user."""
    # scan_iter walks through the keys a few at a time (KEYS would block Redis while it
    # looks at all of them).
    async for key in redis.scan_iter(match=KEY_PREFIX + "*"):
        await redis.delete(key)
