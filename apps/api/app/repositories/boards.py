"""Database queries for boards.

Like every repository, these functions never commit: the service decides when.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.board import Board
from app.models.permission_group import PermissionGroup
from app.models.user_group_assignment import UserGroupAssignment


async def add_board(
    session: AsyncSession, *, owner_id: uuid.UUID, title: str, description: str | None
) -> Board:
    """Add a board. flush() runs the INSERT now, so the board gets its id and timestamps."""
    board = Board(owner_id=owner_id, title=title, description=description)
    session.add(board)
    await session.flush()
    return board


async def get_board(session: AsyncSession, board_id: uuid.UUID) -> Board | None:
    """Return the board with this ID, or None."""
    return await session.get(Board, board_id)


async def get_board_for_update(session: AsyncSession, board_id: uuid.UUID) -> Board | None:
    """Like get_board, but locks the row until this transaction ends.

    Another request that asks for the same lock waits, so moves of lists on one board happen
    one after the other.

    key_share=True is a slightly weaker lock (FOR NO KEY UPDATE). Adding a row that points to
    the board, like an invitation, does not have to wait for it, or make it wait. An invitation
    is saved only after its email is sent, so with the full lock nobody could move a list
    during those seconds.
    """
    return await session.scalar(
        select(Board).where(Board.id == board_id).with_for_update(key_share=True)
    )


async def get_board_and_stop_new_members(
    session: AsyncSession, board_id: uuid.UUID
) -> Board | None:
    """Like get_board_for_update, but with the full lock (FOR UPDATE).

    Nobody can add a row that points to the board until this transaction ends. So nobody joins
    while we look at who is left on the board.
    """
    return await session.scalar(
        select(Board)
        .where(Board.id == board_id)
        .with_for_update()
        # If we had to wait, use the values of now, not the ones this session read before.
        .execution_options(populate_existing=True)
    )


async def get_board_member_ids(session: AsyncSession, board_id: uuid.UUID) -> list[uuid.UUID]:
    """Everyone who has a group on this board (the Owner included)."""
    user_ids = await session.scalars(
        select(UserGroupAssignment.user_id)
        .where(UserGroupAssignment.board_id == board_id)
        .distinct()
    )
    return list(user_ids)


async def delete_board(session: AsyncSession, board: Board) -> None:
    """Delete the board. The database deletes its group assignments too (ON DELETE CASCADE)."""
    await session.delete(board)
    await session.flush()


async def get_boards_with_role_key(
    session: AsyncSession, user_id: uuid.UUID
) -> list[tuple[Board, str]]:
    """The boards this user is a member of, with the key of their group on each board.

    A user has one group per board (a database rule), so a board is never listed twice.
    The most recently changed board comes first.
    """
    rows = await session.execute(
        select(Board, PermissionGroup.key)
        .join(UserGroupAssignment, UserGroupAssignment.board_id == Board.id)
        .join(PermissionGroup, PermissionGroup.id == UserGroupAssignment.group_id)
        .where(UserGroupAssignment.user_id == user_id)
        .order_by(Board.updated_at.desc(), Board.id)
    )
    return [(board, group_key) for board, group_key in rows]
