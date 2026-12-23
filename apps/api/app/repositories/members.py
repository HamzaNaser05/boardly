"""Database queries for the members of a board.

There is no members table: a member is a user who has a group on the board
(docs/permissions.md).
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.permission_group import PermissionGroup
from app.models.user import User
from app.models.user_group_assignment import UserGroupAssignment


async def get_members_with_role_key(
    session: AsyncSession, board_id: uuid.UUID
) -> list[tuple[User, str]]:
    """Everyone who has a group on this board, with the key of that group, sorted by name.

    A user has one group per board (a database rule), so nobody is listed twice.
    """
    rows = await session.execute(
        select(User, PermissionGroup.key)
        .join(UserGroupAssignment, UserGroupAssignment.user_id == User.id)
        .join(PermissionGroup, PermissionGroup.id == UserGroupAssignment.group_id)
        .where(UserGroupAssignment.board_id == board_id)
        # lower(): "ada" and "Ada" sort together. The id breaks a tie between equal names.
        .order_by(func.lower(User.display_name), User.id)
        # The session already holds the logged-in user, from the log-in check. Without this, it
        # would keep the name it read then, even if the name has changed since.
        .execution_options(populate_existing=True)
    )
    return [(user, group_key) for user, group_key in rows]


async def get_membership_for_update(
    session: AsyncSession, *, board_id: uuid.UUID, user_id: uuid.UUID
) -> tuple[UserGroupAssignment, str] | None:
    """The user's membership of this board with the key of their group, or None.

    The membership is locked until this transaction ends, so the role we check is still the
    role when we change it. The group is read afterwards, in a second query: if we had to wait
    for the lock, the role may have changed in the meantime.
    """
    membership = await session.scalar(
        select(UserGroupAssignment)
        .where(UserGroupAssignment.user_id == user_id, UserGroupAssignment.board_id == board_id)
        .with_for_update()
    )
    if membership is None:
        return None
    group = await session.get_one(PermissionGroup, membership.group_id)
    return membership, group.key


async def get_memberships_for_update(
    session: AsyncSession, user_id: uuid.UUID
) -> list[tuple[uuid.UUID, str]]:
    """Every board this user is on, with the key of their group there.

    The memberships are locked until this transaction ends. Like above, the groups are read
    after the lock, in a second query.
    """
    mine = (UserGroupAssignment.user_id == user_id, UserGroupAssignment.board_id.is_not(None))
    await session.execute(
        select(UserGroupAssignment.id)
        .where(*mine)
        .order_by(UserGroupAssignment.id)
        .with_for_update()
    )
    rows = await session.execute(
        select(UserGroupAssignment.board_id, PermissionGroup.key)
        .join(PermissionGroup, PermissionGroup.id == UserGroupAssignment.group_id)
        .where(*mine)
        .order_by(UserGroupAssignment.board_id)
    )
    return [(board_id, group_key) for board_id, group_key in rows if board_id is not None]


async def get_other_members_for_update(
    session: AsyncSession, *, board_id: uuid.UUID, user_id: uuid.UUID
) -> list[tuple[UserGroupAssignment, str, bool]]:
    """Every member except this one: their membership, group key and "is the account active".

    The memberships are locked until this transaction ends, so nobody in the answer can leave
    or get another role. Like above, they are read after the lock, in a second query.
    """
    others = (UserGroupAssignment.board_id == board_id, UserGroupAssignment.user_id != user_id)
    await session.execute(
        select(UserGroupAssignment.id)
        .where(*others)
        # Always in the same order, so two requests never wait for each other forever.
        .order_by(UserGroupAssignment.id)
        .with_for_update()
    )
    rows = await session.execute(
        select(UserGroupAssignment, PermissionGroup.key, User.is_active)
        .join(PermissionGroup, PermissionGroup.id == UserGroupAssignment.group_id)
        .join(User, User.id == UserGroupAssignment.user_id)
        .where(*others)
    )
    return [(membership, group_key, is_active) for membership, group_key, is_active in rows]


async def delete_membership(session: AsyncSession, membership: UserGroupAssignment) -> None:
    """Take away the user's group on the board, so they are not a member any more."""
    await session.delete(membership)
    await session.flush()
