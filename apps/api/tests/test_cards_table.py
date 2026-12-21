"""Tests for the cards table: the rules the database itself guarantees
(docs/data-model.md, FR-LST-03, FR-BRD-04).
"""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.board import Board
from app.models.card import CARD_TITLE_MAX_LENGTH, Card
from app.models.list import List
from tests.helpers import make_board, make_card, make_list
from tests.test_permission_tables import make_user, refused_by_database

pytestmark = pytest.mark.anyio


async def test_a_new_card_gets_its_defaults(db_session: AsyncSession) -> None:
    owner = await make_user(db_session)
    board = await make_board(db_session, owner)
    list_ = await make_list(db_session, board)

    card = await make_card(db_session, list_)
    await db_session.refresh(card)

    assert card.id is not None
    assert card.list_id == list_.id
    assert card.board_id == board.id
    assert card.description is None
    assert card.due_date is None
    assert card.version == 1
    assert card.created_at is not None
    assert card.updated_at is not None


async def test_the_due_date_is_a_date_with_no_time(db_session: AsyncSession) -> None:
    owner = await make_user(db_session)
    board = await make_board(db_session, owner)
    card = await make_card(db_session, await make_list(db_session, board))

    card.due_date = date(2027, 1, 15)
    await db_session.flush()
    await db_session.refresh(card)

    assert card.due_date == date(2027, 1, 15)
    assert type(card.due_date) is date


async def test_a_card_needs_a_list_that_exists(db_session: AsyncSession) -> None:
    owner = await make_user(db_session)
    board = await make_board(db_session, owner)

    async with refused_by_database(db_session, "fk_cards_list_id_lists"):
        db_session.add(
            Card(list_id=uuid.uuid4(), board_id=board.id, title="Lost", position=Decimal(1))
        )
        await db_session.flush()


async def test_a_card_must_have_the_board_of_its_list(db_session: AsyncSession) -> None:
    # board_id is a copy. The database refuses a copy that disagrees with the list.
    owner = await make_user(db_session)
    board = await make_board(db_session, owner)
    other_board = await make_board(db_session, owner, "Other")
    list_ = await make_list(db_session, board)

    async with refused_by_database(db_session, "fk_cards_list_id_lists"):
        db_session.add(
            Card(list_id=list_.id, board_id=other_board.id, title="Wrong", position=Decimal(1))
        )
        await db_session.flush()


async def test_a_title_longer_than_the_limit_is_refused(db_session: AsyncSession) -> None:
    owner = await make_user(db_session)
    board = await make_board(db_session, owner)
    list_ = await make_list(db_session, board)

    with pytest.raises(DBAPIError, match="too long"):
        async with db_session.begin_nested():
            await make_card(db_session, list_, title="x" * (CARD_TITLE_MAX_LENGTH + 1))


async def test_the_position_keeps_many_decimal_digits(db_session: AsyncSession) -> None:
    owner = await make_user(db_session)
    board = await make_board(db_session, owner)
    list_ = await make_list(db_session, board)
    tiny_gap = Decimal("0.000000000000000001")
    first = await make_card(db_session, list_, "First", Decimal(1))
    second = await make_card(db_session, list_, "Second", Decimal(1) + tiny_gap)

    await db_session.refresh(first)
    await db_session.refresh(second)

    assert second.position - first.position == tiny_gap


async def test_deleting_a_list_deletes_its_cards_only(db_session: AsyncSession) -> None:
    owner = await make_user(db_session)
    board = await make_board(db_session, owner)
    doomed_list = await make_list(db_session, board, "Doomed", Decimal(1))
    kept_list = await make_list(db_session, board, "Kept", Decimal(2))
    await make_card(db_session, doomed_list, "Doomed card")
    kept_card = await make_card(db_session, kept_list, "Kept card")

    await db_session.execute(delete(List).where(List.id == doomed_list.id))

    assert list(await db_session.scalars(select(Card.id))) == [kept_card.id]
    assert await db_session.scalar(select(func.count()).select_from(Board)) == 1


async def test_deleting_a_board_deletes_its_lists_and_cards_only(
    db_session: AsyncSession,
) -> None:
    owner = await make_user(db_session)
    board = await make_board(db_session, owner)
    other_board = await make_board(db_session, owner, "Other")
    await make_card(db_session, await make_list(db_session, board), "Doomed card")
    kept_card = await make_card(db_session, await make_list(db_session, other_board), "Kept")

    await db_session.execute(delete(Board).where(Board.id == board.id))

    assert list(await db_session.scalars(select(Card.id))) == [kept_card.id]
    assert await db_session.scalar(select(func.count()).select_from(List)) == 1
