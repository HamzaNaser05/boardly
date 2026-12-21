"""Database queries for lists.

Like every repository, these functions never commit: the service decides when.
"""

import uuid
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.list import List


async def get_last_position(session: AsyncSession, board_id: uuid.UUID) -> Decimal | None:
    """The highest position among the lists of this board, or None if it has no lists."""
    return await session.scalar(select(func.max(List.position)).where(List.board_id == board_id))


async def add_list(
    session: AsyncSession, *, board_id: uuid.UUID, title: str, position: Decimal
) -> List:
    """Add a list. flush() runs the INSERT now, so the list gets its id and timestamps."""
    list_ = List(board_id=board_id, title=title, position=position)
    session.add(list_)
    await session.flush()
    return list_


async def get_lists(session: AsyncSession, board_id: uuid.UUID) -> list[List]:
    """The lists of this board, in order. The id breaks a tie between equal positions."""
    lists = await session.scalars(
        select(List).where(List.board_id == board_id).order_by(List.position, List.id)
    )
    return list(lists)
