"""Tests for the comments table: the rules the database itself guarantees
(docs/data-model.md, FR-CMT-02, FR-LST-03, FR-BRD-04).
"""

import uuid

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.board import Board
from app.models.card import Card
from app.models.comment import Comment
from app.models.list import List
from app.models.user import User
from tests.helpers import make_board, make_card, make_list
from tests.test_permission_tables import make_user, refused_by_database

pytestmark = pytest.mark.anyio


@pytest.fixture
async def owner(db_session: AsyncSession) -> User:
    return await make_user(db_session, "owner@example.com")


@pytest.fixture
async def card(db_session: AsyncSession, owner: User) -> Card:
    board = await make_board(db_session, owner)
    return await make_card(db_session, await make_list(db_session, board))


async def make_comment(session: AsyncSession, card_id: uuid.UUID, author: User) -> Comment:
    comment = Comment(card_id=card_id, author_id=author.id, body="The client approved this.")
    session.add(comment)
    await session.flush()
    return comment


async def test_a_new_comment_is_not_edited(
    db_session: AsyncSession, card: Card, owner: User
) -> None:
    comment = await make_comment(db_session, card.id, owner)
    await db_session.refresh(comment)

    assert comment.id is not None
    assert comment.created_at is not None
    assert comment.edited_at is None


async def test_a_comment_needs_a_card_that_exists(db_session: AsyncSession, owner: User) -> None:
    async with refused_by_database(db_session, "fk_comments_card_id_cards"):
        await make_comment(db_session, uuid.uuid4(), owner)


@pytest.mark.parametrize("deleted", ["card", "list", "board"])
async def test_deleting_a_card_its_list_or_its_board_deletes_its_comments_only(
    db_session: AsyncSession, card: Card, owner: User, deleted: str
) -> None:
    other_board = await make_board(db_session, owner, "Other")
    other_card = await make_card(db_session, await make_list(db_session, other_board))
    other = await make_comment(db_session, other_card.id, owner)
    await make_comment(db_session, card.id, owner)

    statement = {
        "card": delete(Card).where(Card.id == card.id),
        "list": delete(List).where(List.id == card.list_id),
        "board": delete(Board).where(Board.id == card.board_id),
    }[deleted]
    await db_session.execute(statement)

    assert list(await db_session.scalars(select(Comment.id))) == [other.id]


async def test_deleting_the_author_keeps_the_comment(db_session: AsyncSession, card: Card) -> None:
    sara = await make_user(db_session, "sara@example.com")
    comment = await make_comment(db_session, card.id, sara)

    await db_session.execute(delete(User).where(User.id == sara.id))

    await db_session.refresh(comment)
    assert comment.author_id is None
    assert comment.body == "The client approved this."
