"""Small helpers shared by several test files."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.board import Board
from app.models.user import User
from app.repositories.users import create_user


async def make_board(
    session: AsyncSession, owner: User, title: str = "Roadmap", board_id: uuid.UUID | None = None
) -> Board:
    """Save a board. A fixed board_id lets a test use the same ID in several places."""
    board = Board(owner_id=owner.id, title=title)
    if board_id is not None:
        board.id = board_id
    session.add(board)
    await session.flush()
    return board


async def make_boards(session: AsyncSession, *board_ids: uuid.UUID) -> None:
    """Save boards with these IDs (all owned by one new user).

    Board groups are assigned to a board_id, and since M3 the database refuses an ID that
    matches no board.
    """
    owner = await create_user(
        session, email="board-owner@example.com", password_hash="x", display_name="Owner"
    )
    for board_id in board_ids:
        await make_board(session, owner, board_id=board_id)
