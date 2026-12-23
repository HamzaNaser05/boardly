"""Small helpers shared by several test files."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.board import Board
from app.models.card import Card
from app.models.card_assignee import CardAssignee
from app.models.comment import Comment
from app.models.list import List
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


async def make_list(
    session: AsyncSession,
    board: Board,
    title: str = "To do",
    position: Decimal = Decimal(1),
) -> List:
    """Save a list on a board."""
    list_ = List(board_id=board.id, title=title, position=position)
    session.add(list_)
    await session.flush()
    return list_


async def make_card(
    session: AsyncSession,
    list_: List,
    title: str = "Write the report",
    position: Decimal = Decimal(1),
) -> Card:
    """Save a card in a list. The board is the board of the list."""
    card = Card(list_id=list_.id, board_id=list_.board_id, title=title, position=position)
    session.add(card)
    await session.flush()
    return card


async def make_assignee(session: AsyncSession, card: Card, user: User) -> None:
    """Assign a user to a card, without checking that they are a board member."""
    session.add(CardAssignee(card_id=card.id, user_id=user.id))
    await session.flush()


async def make_comment(
    session: AsyncSession,
    card_id: uuid.UUID,
    author: User,
    body: str = "The client approved this.",
    created_at: datetime | None = None,
) -> Comment:
    """Save a comment. A fixed created_at lets a test choose the order."""
    comment = Comment(card_id=card_id, author_id=author.id, body=body)
    if created_at is not None:
        comment.created_at = created_at
    session.add(comment)
    await session.flush()
    return comment


@dataclass
class SavedBoard:
    """The IDs of the board that the saved_board fixture (conftest.py) really commits."""

    board_id: uuid.UUID
    list_id: uuid.UUID
    card_ids: list[uuid.UUID]
