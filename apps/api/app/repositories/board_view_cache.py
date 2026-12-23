"""Redis storage for whole boards (NFR-PERF-04, ADR 0016).

Not a table: it is only a shortcut, so opening a board does not have to ask PostgreSQL again
when nothing changed. Two kinds of keys for every board:

    key   board_view_version:<board id>      value  a number, 1 higher after every change
    key   board_view:<board id>:<version>    value  the board as JSON text

A copy is only used for the version it was made for. We never delete copies: after a change
nobody asks for the old version any more, and it disappears by itself.

Why not simply delete the copy after a change? A slow request could have read the old board from
PostgreSQL just before the change, and save it just after the delete. Then everybody would see
the old board. With a version, that request saves its copy under the old number.
"""

import uuid
from collections.abc import Collection
from datetime import timedelta

from redis.asyncio import Redis

VERSION_PREFIX = "board_view_version:"
COPY_PREFIX = "board_view:"

# Also a safety net: if raising the version ever fails (for example Redis was down at that
# moment), people see an old board for 10 minutes at most.
COPY_LIFETIME = timedelta(minutes=10)


def _version_key(board_id: uuid.UUID) -> str:
    return VERSION_PREFIX + str(board_id)


def _copy_key(board_id: uuid.UUID, version: int) -> str:
    return f"{COPY_PREFIX}{board_id}:{version}"


async def get_version(redis: Redis, board_id: uuid.UUID) -> int:
    """The version of the board now. 0 if it has not changed since we started counting."""
    return int(await redis.get(_version_key(board_id)) or 0)


async def raise_versions(redis: Redis, board_ids: Collection[uuid.UUID]) -> None:
    """These boards changed: their copies do not count any more. Call it AFTER the commit.

    The numbers never expire. If one started again at 0, it could reach the number of an old copy.
    """
    for board_id in board_ids:
        await redis.incr(_version_key(board_id))


async def get_copy(redis: Redis, board_id: uuid.UUID, version: int) -> bytes | str | None:
    """The board as JSON text, or None if there is no copy of this version."""
    return await redis.get(_copy_key(board_id, version))


async def save_copy(redis: Redis, board_id: uuid.UUID, version: int, copy: str) -> None:
    """Save the board. `version` must be read BEFORE the board was read from the database."""
    await redis.set(_copy_key(board_id, version), copy, ex=COPY_LIFETIME)
