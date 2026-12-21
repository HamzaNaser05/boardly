"""Tests for the boards table: the rules the database itself guarantees
(docs/data-model.md, FR-BRD-06).
"""

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.board import BOARD_TITLE_MAX_LENGTH, Board
from app.models.permission_group import GroupScope, PermissionGroup
from app.models.user import User
from app.models.user_group_assignment import UserGroupAssignment
from tests.helpers import make_board
from tests.test_permission_tables import assign, make_group, make_user, refused_by_database

pytestmark = pytest.mark.anyio


async def test_a_board_gets_an_id_and_timestamps_and_may_have_no_description(
    db_session: AsyncSession,
) -> None:
    owner = await make_user(db_session)

    board = await make_board(db_session, owner)

    assert board.id is not None
    assert board.description is None
    assert board.created_at is not None
    assert board.updated_at is not None


async def test_a_board_needs_an_owner_that_exists(db_session: AsyncSession) -> None:
    owner = await make_user(db_session)
    await db_session.execute(delete(User).where(User.id == owner.id))

    async with refused_by_database(db_session, "fk_boards_owner_id_users"):
        await make_board(db_session, owner)


async def test_a_title_longer_than_the_limit_is_refused(db_session: AsyncSession) -> None:
    owner = await make_user(db_session)

    with pytest.raises(DBAPIError, match="too long"):
        async with db_session.begin_nested():
            await make_board(db_session, owner, title="x" * (BOARD_TITLE_MAX_LENGTH + 1))


async def test_a_user_who_owns_a_board_cannot_be_deleted(db_session: AsyncSession) -> None:
    owner = await make_user(db_session)
    board = await make_board(db_session, owner)

    # The service must give the board to someone else first (FR-BRD-06).
    async with refused_by_database(db_session, "fk_boards_owner_id_users"):
        await db_session.execute(delete(User).where(User.id == owner.id))

    # Once the board is gone, the user can go.
    await db_session.execute(delete(Board).where(Board.id == board.id))
    await db_session.execute(delete(User).where(User.id == owner.id))
    assert await db_session.scalar(select(func.count()).select_from(User)) == 0


async def test_deleting_a_board_deletes_its_assignments_only(db_session: AsyncSession) -> None:
    owner = await make_user(db_session)
    other = await make_user(db_session, "other@example.com")
    board = await make_board(db_session, owner)
    other_board = await make_board(db_session, owner, "Other")
    owner_group = await make_group(db_session, "custom_board_group")
    await assign(db_session, owner, owner_group, board_id=board.id)
    await assign(db_session, other, owner_group, board_id=other_board.id)
    system_group = await make_group(db_session, "custom_system_group", scope=GroupScope.SYSTEM)
    await assign(db_session, owner, system_group)

    await db_session.execute(delete(Board).where(Board.id == board.id))

    # The assignment on the deleted board is gone. The one on the other board and the
    # system-wide one stay, and so do the users and the groups.
    remaining = set(await db_session.scalars(select(UserGroupAssignment.board_id)))
    assert remaining == {other_board.id, None}
    assert await db_session.scalar(select(func.count()).select_from(User)) == 2
    assert await db_session.get(PermissionGroup, owner_group.id) is not None
    assert await db_session.get(PermissionGroup, system_group.id) is not None
