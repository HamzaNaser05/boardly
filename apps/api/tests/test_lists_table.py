"""Tests for the lists table: the rules the database itself guarantees
(docs/data-model.md, FR-BRD-04).
"""

import uuid
from decimal import Decimal

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.board import Board
from app.models.list import LIST_TITLE_MAX_LENGTH, List
from tests.helpers import make_board, make_list
from tests.test_permission_tables import make_user, refused_by_database

pytestmark = pytest.mark.anyio


async def test_a_list_gets_an_id_and_timestamps(db_session: AsyncSession) -> None:
    owner = await make_user(db_session)
    board = await make_board(db_session, owner)

    list_ = await make_list(db_session, board)

    assert list_.id is not None
    assert list_.board_id == board.id
    assert list_.created_at is not None
    assert list_.updated_at is not None


async def test_a_list_needs_a_board_that_exists(db_session: AsyncSession) -> None:
    async with refused_by_database(db_session, "fk_lists_board_id_boards"):
        db_session.add(List(board_id=uuid.uuid4(), title="Lost", position=Decimal(1)))
        await db_session.flush()


async def test_a_title_longer_than_the_limit_is_refused(db_session: AsyncSession) -> None:
    owner = await make_user(db_session)
    board = await make_board(db_session, owner)

    with pytest.raises(DBAPIError, match="too long"):
        async with db_session.begin_nested():
            await make_list(db_session, board, title="x" * (LIST_TITLE_MAX_LENGTH + 1))


async def test_the_position_keeps_many_decimal_digits(db_session: AsyncSession) -> None:
    owner = await make_user(db_session)
    board = await make_board(db_session, owner)
    # Putting a list between two others halves the gap, again and again. A float next to 1
    # cannot tell apart numbers closer than about 0.0000000000000002; a Numeric can.
    tiny_gap = Decimal("0.000000000000000001")
    first = await make_list(db_session, board, "First", Decimal(1))
    second = await make_list(db_session, board, "Second", Decimal(1) + tiny_gap)

    await db_session.refresh(first)
    await db_session.refresh(second)

    assert second.position - first.position == tiny_gap


async def test_deleting_a_board_deletes_its_lists_only(db_session: AsyncSession) -> None:
    owner = await make_user(db_session)
    board = await make_board(db_session, owner)
    other_board = await make_board(db_session, owner, "Other")
    await make_list(db_session, board, "Doomed")
    kept = await make_list(db_session, other_board, "Kept")

    await db_session.execute(delete(Board).where(Board.id == board.id))

    remaining = list(await db_session.scalars(select(List.id)))
    assert remaining == [kept.id]
    assert await db_session.scalar(select(func.count()).select_from(Board)) == 1
