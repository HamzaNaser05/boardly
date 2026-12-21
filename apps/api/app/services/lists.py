"""Business rules for lists (FR-LST-01)."""

import uuid
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.list import List
from app.repositories import lists as lists_repo
from app.schemas.list import ListCreate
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
