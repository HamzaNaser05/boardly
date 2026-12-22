"""Business rules for board members: read, change roles, remove, leave (FR-COL-08 to FR-COL-10)."""

import uuid

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenError, NotFoundError
from app.core.events import ActivityEvent
from app.core.permissions import PermissionKey
from app.models.user import User
from app.models.user_group_assignment import UserGroupAssignment
from app.repositories import members as members_repo
from app.repositories.card_assignees import remove_assignee_from_board
from app.repositories.users import get_user_by_id
from app.schemas.board import BoardRole
from app.schemas.member import MemberRead, MemberUpdate
from app.services.boards import ROLE_BY_GROUP_KEY, get_board, get_role_group
from app.services.events import publish_event
from app.services.permissions import clear_user_permissions, get_user_permissions

# The order of the roles in the list: Owner, Admin, Editor, Viewer (as written in BoardRole).
ROLE_ORDER = list(BoardRole)

NOT_A_MEMBER_MESSAGE = "This user is not a member of the board."


async def get_members(session: AsyncSession, board_id: uuid.UUID) -> list[MemberRead]:
    """The members of a board: the Owner first, then by role, and by name inside a role."""
    # A Super Admin passes the permission check for any board ID, so check the board exists.
    await get_board(session, board_id)

    rows = await members_repo.get_members_with_role_key(session, board_id)
    members = [
        MemberRead(id=user.id, display_name=user.display_name, role=ROLE_BY_GROUP_KEY[group_key])
        for user, group_key in rows
    ]
    # The rows are already sorted by name, and sorted() keeps that order inside each role.
    return sorted(members, key=lambda member: ROLE_ORDER.index(member.role))


async def change_role(
    session: AsyncSession,
    redis: Redis,
    actor: User,
    board_id: uuid.UUID,
    user_id: uuid.UUID,
    data: MemberUpdate,
) -> MemberRead:
    """Give a member another role (FR-COL-08). The role they already have changes nothing."""
    membership, old_role = await _get_membership(session, board_id, user_id)
    await _check_may_manage(session, redis, actor, board_id, old_role, data.role)

    if data.role != old_role:
        group = await get_role_group(session, data.role)
        membership.group_id = group.id
        membership.granted_by = actor.id
        await session.commit()

        # Their groups changed, so forget what we saved about them (docs/permissions.md).
        await clear_user_permissions(redis, user_id)
        await publish_event(
            redis,
            ActivityEvent.MEMBER_ROLE_CHANGED,
            board_id=board_id,
            actor_id=actor.id,
            payload={"user_id": user_id, "role": data.role},
        )

    user = await get_user_by_id(session, user_id)
    if user is None:
        # The account was deleted just now.
        raise NotFoundError(NOT_A_MEMBER_MESSAGE)
    return MemberRead(id=user.id, display_name=user.display_name, role=data.role)


async def remove_member(
    session: AsyncSession, redis: Redis, actor: User, board_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    """Remove someone from the board (FR-COL-08, FR-COL-09)."""
    membership, role = await _get_membership(session, board_id, user_id)
    await _check_may_manage(session, redis, actor, board_id, role)
    await _end_membership(session, redis, actor, membership, board_id)


async def leave_board(session: AsyncSession, redis: Redis, user: User, board_id: uuid.UUID) -> None:
    """The user leaves the board. Everyone may, except the Owner (FR-COL-10)."""
    membership, role = await _get_membership(session, board_id, user.id)
    if role is BoardRole.OWNER:
        raise ForbiddenError("The Owner cannot leave the board.")
    await _end_membership(session, redis, user, membership, board_id)


async def _get_membership(
    session: AsyncSession, board_id: uuid.UUID, user_id: uuid.UUID
) -> tuple[UserGroupAssignment, BoardRole]:
    """The membership, locked, with the role. 404 if the user is not a member.

    The same answer for a user who does not exist, so nobody can use this to find accounts.
    """
    found = await members_repo.get_membership_for_update(
        session, board_id=board_id, user_id=user_id
    )
    if found is None:
        raise NotFoundError(NOT_A_MEMBER_MESSAGE)
    membership, group_key = found
    return membership, ROLE_BY_GROUP_KEY[group_key]


async def _check_may_manage(
    session: AsyncSession, redis: Redis, actor: User, board_id: uuid.UUID, *roles: BoardRole
) -> None:
    """May the actor manage a member with these roles (the current one, and the new one)?

    The router already checked member.manage, which is enough for Editors and Viewers.
    """
    if BoardRole.OWNER in roles:
        # Removing the Owner also has to pass the board to somebody else (FR-BRD-06).
        raise ForbiddenError("The Owner of the board cannot be changed or removed.")
    if BoardRole.ADMIN in roles:
        permissions = await get_user_permissions(session, redis, actor.id, board_id)
        if PermissionKey.MEMBER_MANAGE_ADMINS not in permissions:
            raise ForbiddenError("Only the board Owner can add, change or remove Admins.")


async def _end_membership(
    session: AsyncSession,
    redis: Redis,
    actor: User,
    membership: UserGroupAssignment,
    board_id: uuid.UUID,
) -> None:
    """Remove the member and their card assignments in one commit, then tell everyone."""
    user_id = membership.user_id
    # After the lock on the membership: nobody can assign them to a card any more.
    await remove_assignee_from_board(session, board_id=board_id, user_id=user_id)
    await members_repo.delete_membership(session, membership)
    await session.commit()

    # First forget their permissions, then publish: the live connection of the removed member
    # checks them again when it gets this event (app/routers/live.py).
    await clear_user_permissions(redis, user_id)
    await publish_event(
        redis,
        ActivityEvent.MEMBER_REMOVED,
        board_id=board_id,
        actor_id=actor.id,
        payload={"user_id": user_id},
    )
