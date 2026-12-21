"""Business rules for lists (FR-LST-01 to FR-LST-03)."""

import uuid
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.models.list import List
from app.repositories import lists as lists_repo
from app.schemas.list import ListCreate, ListUpdate
from app.services.boards import get_board

# The gap between two lists added one after the other: 1024, 2048, 3072... A big gap leaves
# room to drop a list between two others many times before positions get very close (M4).
LIST_POSITION_STEP = Decimal(1024)


async def create_list(session: AsyncSession, board_id: uuid.UUID, data: ListCreate) -> List:
    """Add a list at the end of the board (FR-LST-01).

    The server chooses the position: a client never does. The permission check has already
    run.
    """
    # A Super Admin passes the permission check for any board ID, so check the board exists.
    await get_board(session, board_id)

    last_position = await lists_repo.get_last_position(session, board_id)
    position = LIST_POSITION_STEP if last_position is None else last_position + LIST_POSITION_STEP

    list_ = await lists_repo.add_list(
        session, board_id=board_id, title=data.title, position=position
    )
    await session.commit()
    return list_


async def get_lists(session: AsyncSession, board_id: uuid.UUID) -> list[List]:
    """The lists of a board, in order. The board must exist (404 otherwise)."""
    await get_board(session, board_id)
    return await lists_repo.get_lists(session, board_id)


async def get_list(session: AsyncSession, board_id: uuid.UUID, list_id: uuid.UUID) -> List:
    """Return the list, or answer 404.

    The same answer for a list that does not exist and for a list of another board. The
    permission check has already run, but only for the board in the URL.
    """
    list_ = await lists_repo.get_list(session, board_id, list_id)
    if list_ is None:
        raise NotFoundError("List not found.")
    return list_


async def rename_list(
    session: AsyncSession, board_id: uuid.UUID, list_id: uuid.UUID, data: ListUpdate
) -> List:
    """Change the title of a list (FR-LST-02)."""
    list_ = await get_list(session, board_id, list_id)
    list_.title = data.title
    await session.commit()
    # updated_at was changed by the database, so read the list again before returning it.
    await session.refresh(list_)
    return list_


async def delete_list(session: AsyncSession, board_id: uuid.UUID, list_id: uuid.UUID) -> None:
    """Delete a list (FR-LST-03).

    Its cards will be deleted by the database once the cards table exists.
    """
    list_ = await get_list(session, board_id, list_id)
    await lists_repo.delete_list(session, list_)
    await session.commit()
