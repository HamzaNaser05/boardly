"""Tests for the permission tables: the rules the database itself guarantees
(docs/data-model.md, docs/permissions.md).

The rule "a board group needs a board_id, a system group must not have one" is checked in
the service layer (a later PR), so it is not tested here.
"""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import pytest
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.permission import Permission
from app.models.permission_group import GroupScope, PermissionGroup, PermissionGroupPermission
from app.models.user import User
from app.models.user_group_assignment import UserGroupAssignment
from app.repositories.users import create_user
from tests.helpers import make_board

pytestmark = pytest.mark.anyio

# Not a real hash: the users table only stores text.
FAKE_PASSWORD_HASH = "not-a-real-hash"


@asynccontextmanager
async def refused_by_database(session: AsyncSession, rule: str) -> AsyncIterator[None]:
    """Check that the database refuses what is done inside the `with` block.

    `rule` is the name of the constraint or index that must say no. The block runs in a
    "savepoint", so the refusal undoes only that block and the test can go on using the
    same session afterwards.
    """
    with pytest.raises(IntegrityError, match=rule):
        async with session.begin_nested():
            yield


async def make_user(session: AsyncSession, email: str = "hamza@example.com") -> User:
    return await create_user(
        session, email=email, password_hash=FAKE_PASSWORD_HASH, display_name="Hamza"
    )


async def make_permission(session: AsyncSession, key: str = "card.delete") -> Permission:
    permission = Permission(key=key, description="Delete cards")
    session.add(permission)
    await session.flush()
    return permission


async def make_group(
    session: AsyncSession,
    key: str = "board_editor",
    scope: GroupScope = GroupScope.BOARD,
    created_by: uuid.UUID | None = None,
) -> PermissionGroup:
    group = PermissionGroup(key=key, name="A group", scope=scope, created_by=created_by)
    session.add(group)
    await session.flush()
    return group


async def assign(
    session: AsyncSession,
    user: User,
    group: PermissionGroup,
    board_id: uuid.UUID | None = None,
    granted_by: uuid.UUID | None = None,
) -> UserGroupAssignment:
    assignment = UserGroupAssignment(
        user_id=user.id, group_id=group.id, board_id=board_id, granted_by=granted_by
    )
    session.add(assignment)
    await session.flush()
    return assignment


async def count(session: AsyncSession, table: type[object]) -> int:
    return await session.scalar(select(func.count()).select_from(table)) or 0


@pytest.fixture(autouse=True)
async def empty_permission_tables(db_session: AsyncSession) -> None:
    """Start every test with no permissions and no groups.

    The test database already holds the seeded ones. We delete them inside the test's own
    transaction, which is rolled back at the end, so the seed is back for the next test.
    """
    await db_session.execute(delete(PermissionGroup))
    await db_session.execute(delete(Permission))


# --- permissions -----------------------------------------------------------------------


async def test_a_new_permission_gets_an_id(db_session: AsyncSession) -> None:
    permission = await make_permission(db_session)

    assert permission.id is not None


async def test_two_permissions_cannot_have_the_same_key(db_session: AsyncSession) -> None:
    await make_permission(db_session, "card.delete")

    async with refused_by_database(db_session, "uq_permissions_key"):
        await make_permission(db_session, "card.delete")


# --- permission groups -----------------------------------------------------------------


async def test_a_new_group_gets_the_defaults(db_session: AsyncSession) -> None:
    group = await make_group(db_session, scope=GroupScope.SYSTEM)

    assert group.id is not None
    assert group.is_builtin is False
    assert group.created_by is None
    assert group.created_at is not None
    assert group.updated_at is not None


async def test_the_scope_is_stored_as_its_value(db_session: AsyncSession) -> None:
    await make_group(db_session, "a_system_group", GroupScope.SYSTEM)
    await make_group(db_session, "a_board_group", GroupScope.BOARD)

    stored = (await db_session.scalars(text("SELECT scope::text FROM permission_groups"))).all()

    assert sorted(stored) == ["board", "system"]


async def test_the_database_refuses_a_scope_that_does_not_exist(db_session: AsyncSession) -> None:
    with pytest.raises(DBAPIError, match="invalid input value for enum group_scope"):
        async with db_session.begin_nested():
            await db_session.execute(
                text(
                    "INSERT INTO permission_groups (key, name, scope) "
                    "VALUES ('x', 'X', 'everywhere')"
                )
            )


async def test_two_groups_cannot_have_the_same_key(db_session: AsyncSession) -> None:
    await make_group(db_session, "board_editor")

    async with refused_by_database(db_session, "uq_permission_groups_key"):
        await make_group(db_session, "board_editor")


async def test_the_creator_of_a_group_can_be_deleted_and_the_group_stays(
    db_session: AsyncSession,
) -> None:
    creator = await make_user(db_session)
    group = await make_group(db_session, "custom_group", GroupScope.SYSTEM, created_by=creator.id)

    await db_session.execute(delete(User).where(User.id == creator.id))
    await db_session.refresh(group)

    assert group.created_by is None


# --- which permissions a group has -----------------------------------------------------


async def test_a_group_cannot_have_the_same_permission_twice(db_session: AsyncSession) -> None:
    group = await make_group(db_session)
    permission = await make_permission(db_session)
    db_session.add(PermissionGroupPermission(group_id=group.id, permission_id=permission.id))
    await db_session.flush()

    async with refused_by_database(db_session, "pk_permission_group_permissions"):
        db_session.add(PermissionGroupPermission(group_id=group.id, permission_id=permission.id))
        await db_session.flush()


async def test_deleting_a_group_deletes_its_permission_rows(db_session: AsyncSession) -> None:
    group = await make_group(db_session)
    permission = await make_permission(db_session)
    db_session.add(PermissionGroupPermission(group_id=group.id, permission_id=permission.id))
    await db_session.flush()

    await db_session.execute(delete(PermissionGroup).where(PermissionGroup.id == group.id))

    assert await count(db_session, PermissionGroupPermission) == 0
    # The permission itself is still there: other groups may have it.
    assert await count(db_session, Permission) == 1


async def test_deleting_a_permission_deletes_the_rows_that_mention_it(
    db_session: AsyncSession,
) -> None:
    group = await make_group(db_session)
    permission = await make_permission(db_session)
    db_session.add(PermissionGroupPermission(group_id=group.id, permission_id=permission.id))
    await db_session.flush()

    await db_session.execute(delete(Permission).where(Permission.id == permission.id))

    assert await count(db_session, PermissionGroupPermission) == 0
    assert await count(db_session, PermissionGroup) == 1


# --- who has which group ---------------------------------------------------------------


async def test_a_new_assignment_gets_an_id_and_a_time(db_session: AsyncSession) -> None:
    user = await make_user(db_session)
    group = await make_group(db_session, scope=GroupScope.SYSTEM)

    assignment = await assign(db_session, user, group)

    assert assignment.id is not None
    assert assignment.created_at is not None
    assert assignment.board_id is None
    assert assignment.granted_by is None


async def test_a_user_has_only_one_group_on_a_board(db_session: AsyncSession) -> None:
    user = await make_user(db_session)
    editor = await make_group(db_session, "board_editor")
    viewer = await make_group(db_session, "board_viewer")
    board_id = (await make_board(db_session, user)).id
    await assign(db_session, user, editor, board_id)

    # A different group does not help: it is one role per user on a board.
    async with refused_by_database(db_session, "uq_user_group_assignments_user_id_board_id"):
        await assign(db_session, user, viewer, board_id)


async def test_a_user_can_have_a_group_on_two_different_boards(db_session: AsyncSession) -> None:
    user = await make_user(db_session)
    editor = await make_group(db_session, "board_editor")

    first_board = await make_board(db_session, user, "First")
    second_board = await make_board(db_session, user, "Second")

    await assign(db_session, user, editor, first_board.id)
    await assign(db_session, user, editor, second_board.id)

    assert await count(db_session, UserGroupAssignment) == 2


async def test_two_users_can_have_the_same_group_on_the_same_board(
    db_session: AsyncSession,
) -> None:
    first = await make_user(db_session, "first@example.com")
    second = await make_user(db_session, "second@example.com")
    editor = await make_group(db_session, "board_editor")
    board_id = (await make_board(db_session, first)).id

    await assign(db_session, first, editor, board_id)
    await assign(db_session, second, editor, board_id)

    assert await count(db_session, UserGroupAssignment) == 2


async def test_a_user_has_a_system_group_only_once(db_session: AsyncSession) -> None:
    user = await make_user(db_session)
    super_admin = await make_group(db_session, "super_admin", GroupScope.SYSTEM)
    await assign(db_session, user, super_admin)

    # Two empty board_ids are "different" for a plain unique rule: the partial index
    # is what stops the second row.
    async with refused_by_database(db_session, "uq_user_group_assignments_user_id_group_id"):
        await assign(db_session, user, super_admin)


async def test_a_user_can_have_two_different_system_groups(db_session: AsyncSession) -> None:
    user = await make_user(db_session)
    regular_user = await make_group(db_session, "user", GroupScope.SYSTEM)
    auditor = await make_group(db_session, "auditor", GroupScope.SYSTEM)

    await assign(db_session, user, regular_user)
    await assign(db_session, user, auditor)

    assert await count(db_session, UserGroupAssignment) == 2


async def test_a_user_can_have_a_system_group_and_a_board_group(
    db_session: AsyncSession,
) -> None:
    user = await make_user(db_session)
    regular_user = await make_group(db_session, "user", GroupScope.SYSTEM)
    editor = await make_group(db_session, "board_editor")

    board = await make_board(db_session, user)

    await assign(db_session, user, regular_user)
    await assign(db_session, user, editor, board.id)

    assert await count(db_session, UserGroupAssignment) == 2


async def test_deleting_a_user_deletes_their_assignments(db_session: AsyncSession) -> None:
    user = await make_user(db_session)
    other = await make_user(db_session, "other@example.com")
    group = await make_group(db_session, scope=GroupScope.SYSTEM)
    await assign(db_session, user, group)
    await assign(db_session, other, group)

    await db_session.execute(delete(User).where(User.id == user.id))

    remaining = (await db_session.scalars(select(UserGroupAssignment.user_id))).all()
    assert remaining == [other.id]


async def test_deleting_the_user_who_granted_a_group_keeps_the_assignment(
    db_session: AsyncSession,
) -> None:
    admin = await make_user(db_session, "admin@example.com")
    user = await make_user(db_session)
    group = await make_group(db_session, scope=GroupScope.SYSTEM)
    assignment = await assign(db_session, user, group, granted_by=admin.id)

    await db_session.execute(delete(User).where(User.id == admin.id))
    await db_session.refresh(assignment)

    assert assignment.granted_by is None
    assert assignment.user_id == user.id


async def test_a_group_that_somebody_holds_cannot_be_deleted(db_session: AsyncSession) -> None:
    user = await make_user(db_session)
    group = await make_group(db_session, scope=GroupScope.SYSTEM)
    await assign(db_session, user, group)

    async with refused_by_database(db_session, "fk_user_group_assignments_group_id"):
        await db_session.execute(delete(PermissionGroup).where(PermissionGroup.id == group.id))

    # Once nobody holds it any more, it can go.
    await db_session.execute(delete(UserGroupAssignment))
    await db_session.execute(delete(PermissionGroup).where(PermissionGroup.id == group.id))
    assert await count(db_session, PermissionGroup) == 0


async def test_an_assignment_must_point_at_a_board_that_exists(db_session: AsyncSession) -> None:
    user = await make_user(db_session)
    editor = await make_group(db_session, "board_editor")

    async with refused_by_database(db_session, "fk_user_group_assignments_board_id_boards"):
        await assign(db_session, user, editor, board_id=uuid.uuid4())
