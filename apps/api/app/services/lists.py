"""Business rules for lists (FR-LST-01 to FR-LST-04)."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.core.positions import place_after, position_after
from app.models.list import List
from app.repositories import boards as boards_repo
from app.repositories import lists as lists_repo
from app.schemas.list import ListCreate, ListMove, ListUpdate
from app.services.boards import get_board


async def create_list(session: AsyncSession, board_id: uuid.UUID, data: ListCreate) -> List:
    """Add a list at the end of the board (FR-LST-01).

    The server chooses the position: a client never does. The permission check has already
    run.
    """
    # A Super Admin passes the permission check for any board ID, so check the board exists.
    await get_board(session, board_id)

    last_position = await lists_repo.get_last_position(session, board_id)
    position = position_after(last_position)

    list_ = await lists_repo.add_list(
        session, board_id=board_id, title=data.title, position=position
    )
    await session.commit()
    return list_


async def get_lists(session: AsyncSession, board_id: uuid.UUID) -> list[List]:
    """The lists of a board, in order. The board must exist (404 otherwise)."""
    await get_board(session, board_id)
    return await lists_repo.get_lists(session, board_id)


async def get_list(
    session: AsyncSession, board_id: uuid.UUID, list_id: uuid.UUID, *, for_update: bool = False
) -> List:
    """Return the list, or answer 404.

    The same answer for a list that does not exist and for a list of another board. The
    permission check has already run, but only for the board in the URL.
    for_update=True also locks the list until this transaction ends.
    """
    list_ = await lists_repo.get_list(session, board_id, list_id, for_update=for_update)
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


async def move_list(
    session: AsyncSession, board_id: uuid.UUID, list_id: uuid.UUID, data: ListMove
) -> List:
    """Put a list right after another list of the board, or first (FR-LST-04)."""
    # Lock the board first. Without this, two moves at the same moment could read the same
    # neighbours and choose the same position.
    if await boards_repo.get_board_for_update(session, board_id) is None:
        raise NotFoundError("Board not found.")
    list_ = await get_list(session, board_id, list_id)

    others = await lists_repo.get_other_positions(session, board_id, list_id)
    placement = place_after(others, data.after_list_id)
    if placement.renumbered:
        await lists_repo.save_positions(session, placement.renumbered)

    list_.position = placement.position
    await session.commit()
    # updated_at was changed by the database, so read the list again before returning it.
    await session.refresh(list_)
    return list_


async def delete_list(session: AsyncSession, board_id: uuid.UUID, list_id: uuid.UUID) -> None:
    """Delete a list (FR-LST-03).

    Its cards are deleted by the database (ON DELETE CASCADE on cards).
    """
    list_ = await get_list(session, board_id, list_id)
    await lists_repo.delete_list(session, list_)
    await session.commit()
