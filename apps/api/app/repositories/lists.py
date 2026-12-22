"""Database queries for lists.

Like every repository, these functions never commit: the service decides when.
"""

import uuid
from decimal import Decimal

from sqlalchemy import case, func, select, update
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


async def get_list(
    session: AsyncSession, board_id: uuid.UUID, list_id: uuid.UUID, *, for_update: bool = False
) -> List | None:
    """Return the list with this ID, but only if it belongs to this board, or None.

    Asking for both IDs matters: the permission check only looked at the board, so a list of
    another board must look like a list that does not exist.
    for_update=True locks the row until this transaction ends: another request that asks for
    the same lock, or that deletes the list, waits.
    """
    query = select(List).where(List.id == list_id, List.board_id == board_id)
    if for_update:
        query = query.with_for_update()
    return await session.scalar(query)


async def get_other_positions(
    session: AsyncSession, board_id: uuid.UUID, list_id: uuid.UUID
) -> list[tuple[uuid.UUID, Decimal]]:
    """The (id, position) of every list of this board except this one, in order."""
    rows = await session.execute(
        select(List.id, List.position)
        .where(List.board_id == board_id, List.id != list_id)
        .order_by(List.position, List.id)
    )
    return [(other_id, position) for other_id, position in rows]


async def save_positions(session: AsyncSession, positions: dict[uuid.UUID, Decimal]) -> None:
    """Give each list (by ID) its new position, in one statement.

    updated_at keeps its value: numbering the lists again is not a change the user made.
    """
    await session.execute(
        update(List)
        .where(List.id.in_(positions))
        .values(position=case(positions, value=List.id), updated_at=List.updated_at)
    )


async def delete_list(session: AsyncSession, list_: List) -> None:
    """Delete the list. Its cards go with it (ON DELETE CASCADE)."""
    await session.delete(list_)
    await session.flush()
