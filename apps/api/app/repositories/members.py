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
    )
    return [(user, group_key) for user, group_key in rows]
