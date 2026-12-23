"""Loads a whole board at once, from Redis if possible (NFR-PERF-04, ADR 0016).

`publish_event` makes the saved copy out of date after every change on the board. A new name of
a user is not a board event, so whoever changes a name calls `forget_boards_of_user`.
"""

import logging
import uuid

from pydantic import ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import board_view_cache
from app.repositories import boards as boards_repo
from app.schemas.board import BoardRead
from app.schemas.board_view import SharedBoardView
from app.schemas.card import CardRead
from app.schemas.list import ListRead
from app.services.boards import get_board
from app.services.cards import get_cards
from app.services.lists import get_lists
from app.services.members import get_members

logger = logging.getLogger("app.board_view")


async def get_shared_board_view(
    session: AsyncSession, redis: Redis, board_id: uuid.UUID
) -> SharedBoardView:
    """The board with its lists, cards and members. 404 if it does not exist.

    The permission check must run before this: a copy is the same for everyone.
    If Redis has a problem, the board comes from PostgreSQL: the cache only makes it faster.
    """
    try:
        # First the version, then the board. If the board changes in between, we save our copy
        # under the old number, where nobody looks for it.
        version = await board_view_cache.get_version(redis, board_id)
        copy = await board_view_cache.get_copy(redis, board_id, version)
    except RedisError:
        logger.exception("board copy not read", extra={"data": {"board_id": str(board_id)}})
        return await _load(session, board_id)

    if copy is not None:
        try:
            return SharedBoardView.model_validate_json(copy)
        except ValidationError:
            # Saved by an older version of the app, with other fields. Make a new one.
            logger.warning("board copy not usable", extra={"data": {"board_id": str(board_id)}})

    view = await _load(session, board_id)
    try:
        await board_view_cache.save_copy(redis, board_id, version, view.model_dump_json())
    except RedisError:
        logger.exception("board copy not saved", extra={"data": {"board_id": str(board_id)}})
    return view


async def _load(session: AsyncSession, board_id: uuid.UUID) -> SharedBoardView:
    """Read everything from PostgreSQL."""
    board = await get_board(session, board_id)
    # The members first: this also reads the names again, and the cards show the same people.
    members = await get_members(session, board_id)
    return SharedBoardView(
        board=BoardRead.model_validate(board),
        lists=[ListRead.model_validate(list_) for list_ in await get_lists(session, board_id)],
        cards=[CardRead.model_validate(card) for card in await get_cards(session, board_id)],
        members=members,
    )


async def forget_boards_of_user(session: AsyncSession, redis: Redis, user_id: uuid.UUID) -> None:
    """After the commit of a new name: every board that shows this user has changed.

    Like publish_event, it never fails the request: the new name is already saved.
    """
    board_ids = await boards_repo.get_board_ids_of_member(session, user_id)
    try:
        await board_view_cache.raise_versions(redis, board_ids)
    except RedisError:
        logger.exception("board copies not forgotten", extra={"data": {"user_id": str(user_id)}})
