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
