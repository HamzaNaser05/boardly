"""Business rules for board members: read, change roles, remove, leave (FR-COL-08 to FR-COL-10).

When the Owner is removed or demoted, the board passes to somebody else (FR-BRD-06, ADR 0013).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.core.events import ActivityEvent
from app.core.permissions import PermissionKey
from app.models.user import User
from app.models.user_group_assignment import UserGroupAssignment
from app.repositories import boards as boards_repo
from app.repositories import members as members_repo
from app.repositories.card_assignees import remove_assignee_from_board
from app.repositories.users import get_user_by_id
from app.schemas.board import BoardRole
from app.schemas.member import MemberRead, MemberUpdate
from app.services.activity import log_activity
from app.services.boards import (
    ROLE_BY_GROUP_KEY,
    delete_board,
    delete_board_without_commit,
    get_board,
    get_role_group,
    tell_board_deleted,
)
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
    """Give a member another role (FR-COL-08). The role they already have changes nothing.

    If the Owner gets another role, the board passes to somebody else (FR-BRD-06).
    """
    membership, old_role = await _get_membership(session, board_id, user_id)
    await _check_may_manage(session, redis, actor, board_id, old_role, data.role)

    if data.role != old_role:
        new_owner_id = None
        if old_role is BoardRole.OWNER:
            new_owner_id = await transfer_ownership(session, board_id)
            if new_owner_id is None:
                raise ConflictError("There is nobody else on this board who can become the Owner.")

        group = await get_role_group(session, data.role)
        membership.group_id = group.id
        membership.granted_by = actor.id
        if new_owner_id is not None:
            await _log_role_changed(session, actor, board_id, new_owner_id, BoardRole.OWNER)
        await _log_role_changed(session, actor, board_id, user_id, data.role)
        await session.commit()

        if new_owner_id is not None:
            await _tell_role_changed(redis, actor, board_id, new_owner_id, BoardRole.OWNER)
        await _tell_role_changed(redis, actor, board_id, user_id, data.role)

    user = await get_user_by_id(session, user_id)
    if user is None:
        # The account was deleted just now.
        raise NotFoundError(NOT_A_MEMBER_MESSAGE)
    return MemberRead(id=user.id, display_name=user.display_name, role=data.role)


async def remove_member(
    session: AsyncSession, redis: Redis, actor: User, board_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    """Remove someone from the board (FR-COL-08, FR-COL-09).

    If it is the Owner, the board passes to somebody else. If nobody is left, it is deleted
    (FR-BRD-06).
    """
    membership, role = await _get_membership(session, board_id, user_id)
    await _check_may_manage(session, redis, actor, board_id, role)

    new_owner_id = None
    if role is BoardRole.OWNER:
        new_owner_id = await transfer_ownership(session, board_id)
        if new_owner_id is None:
            await delete_board(session, redis, actor, board_id)
            return
    await _end_membership(session, redis, actor, membership, board_id, new_owner_id)


async def leave_board(session: AsyncSession, redis: Redis, user: User, board_id: uuid.UUID) -> None:
    """The user leaves the board. Everyone may, except the Owner (FR-COL-10)."""
    membership, role = await _get_membership(session, board_id, user.id)
    if role is BoardRole.OWNER:
        raise ForbiddenError("The Owner cannot leave the board.")
    await _end_membership(session, redis, user, membership, board_id)


@dataclass
class LeftBoard:
    """What happened to one board of a deleted account. We need it again after the commit."""

    board_id: uuid.UUID
    # Who got the board, if the deleted user was the Owner.
    new_owner_id: uuid.UUID | None = None
    # Who was a member, if the board was deleted because nobody else was on it. Otherwise None.
    deleted_member_ids: list[uuid.UUID] | None = None


async def leave_all_boards_without_commit(
    session: AsyncSession, actor: User, user_id: uuid.UUID
) -> list[LeftBoard]:
    """Before an account is deleted: pass on, or delete, the boards it owns (FR-BRD-06).

    Lock the user first, so they cannot join or create a board while this runs. Their group on
    each board and their card assignments are not removed here: the database does that when the
    user is deleted. The caller commits, and then calls tell_left_boards.
    """
    left = []
    for board_id, group_key in await members_repo.get_memberships_for_update(session, user_id):
        board = LeftBoard(board_id)
        left.append(board)
        if ROLE_BY_GROUP_KEY[group_key] is BoardRole.OWNER:
            board.new_owner_id = await transfer_ownership(session, board_id)
            if board.new_owner_id is None:
                board.deleted_member_ids = await delete_board_without_commit(
                    session, actor, board_id
                )
                continue
        await _log_removed(session, actor, board_id, user_id, board.new_owner_id)
    return left


async def tell_left_boards(
    redis: Redis, actor: User, user_id: uuid.UUID, left: list[LeftBoard]
) -> None:
    """After the commit: tell everyone viewing these boards what happened."""
    for board in left:
        if board.deleted_member_ids is not None:
            await tell_board_deleted(redis, actor, board.board_id, board.deleted_member_ids)
        else:
            await _tell_removed(redis, actor, board.board_id, user_id, board.new_owner_id)


async def transfer_ownership(session: AsyncSession, board_id: uuid.UUID) -> uuid.UUID | None:
    """Make another member the Owner of the board, and return who (FR-BRD-06, ADR 0013).

    The Owner is stored twice (boards.owner_id and the Owner group). This is the only function
    that changes it, and it changes both. It does not commit: the caller also has to remove or
    demote the old Owner, and then commits everything together.

    Returns None, and changes nothing, if there is no other member.
    """
    board = await boards_repo.get_board_and_stop_new_members(session, board_id)
    if board is None:
        raise NotFoundError("Board not found.")
    others = await members_repo.get_other_members_for_update(
        session, board_id=board_id, user_id=board.owner_id
    )
    if not others:
        return None

    def order(
        other: tuple[UserGroupAssignment, str, bool],
    ) -> tuple[bool, int, datetime, uuid.UUID]:
        """Who comes first. The parts are compared from left to right."""
        membership, group_key, is_active = other
        return (
            # Active accounts first (False sorts before True): a deactivated user cannot log in.
            not is_active,
            # Then the highest role: Admin, Editor, Viewer.
            ROLE_ORDER.index(ROLE_BY_GROUP_KEY[group_key]),
            # Then who has been on the board the longest. The ID breaks a tie.
            membership.created_at,
            membership.id,
        )

    new_owner, _, _ = min(others, key=order)
    new_owner.group_id = (await get_role_group(session, BoardRole.OWNER)).id
    # Nobody chose them: it is automatic.
    new_owner.granted_by = None
    board.owner_id = new_owner.user_id
    return new_owner.user_id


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
        # The Owner has member.manage_admins too, but only on their own board. Without a
        # board_id only the system groups count, so this asks "do they have it everywhere?".
        permissions = await get_user_permissions(session, redis, actor.id)
        if PermissionKey.MEMBER_MANAGE_ADMINS not in permissions:
            raise ForbiddenError("Only a Super Admin can change or remove the Owner.")
    if BoardRole.ADMIN in roles:
        permissions = await get_user_permissions(session, redis, actor.id, board_id)
        if PermissionKey.MEMBER_MANAGE_ADMINS not in permissions:
            raise ForbiddenError("Only the board Owner can add, change or remove Admins.")


async def _log_role_changed(
    session: AsyncSession, actor: User, board_id: uuid.UUID, user_id: uuid.UUID, role: BoardRole
) -> None:
    """Before the commit: write the new role in the activity log."""
    await log_activity(
        session,
        ActivityEvent.MEMBER_ROLE_CHANGED,
        board_id=board_id,
        actor_id=actor.id,
        payload={"user_id": user_id, "role": role},
    )


async def _tell_role_changed(
    redis: Redis, actor: User, board_id: uuid.UUID, user_id: uuid.UUID, role: BoardRole
) -> None:
    """After the commit: forget the permissions we saved for the member, then tell everyone."""
    await clear_user_permissions(redis, user_id)
    await publish_event(
        redis,
        ActivityEvent.MEMBER_ROLE_CHANGED,
        board_id=board_id,
        actor_id=actor.id,
        payload={"user_id": user_id, "role": role},
    )


async def _end_membership(
    session: AsyncSession,
    redis: Redis,
    actor: User,
    membership: UserGroupAssignment,
    board_id: uuid.UUID,
    new_owner_id: uuid.UUID | None = None,
) -> None:
    """Remove the member and their card assignments in one commit, then tell everyone.

    new_owner_id: who got the board in the same transaction, if the member was the Owner.
    """
    user_id = membership.user_id
    # After the lock on the membership: nobody can assign them to a card any more.
    await remove_assignee_from_board(session, board_id=board_id, user_id=user_id)
    await members_repo.delete_membership(session, membership)
    await _log_removed(session, actor, board_id, user_id, new_owner_id)
    await session.commit()
    await _tell_removed(redis, actor, board_id, user_id, new_owner_id)


async def _log_removed(
    session: AsyncSession,
    actor: User,
    board_id: uuid.UUID,
    user_id: uuid.UUID,
    new_owner_id: uuid.UUID | None,
) -> None:
    """Before the commit: log who left the board, and first who is the new Owner, if any."""
    if new_owner_id is not None:
        await _log_role_changed(session, actor, board_id, new_owner_id, BoardRole.OWNER)
    await log_activity(
        session,
        ActivityEvent.MEMBER_REMOVED,
        board_id=board_id,
        actor_id=actor.id,
        payload={"user_id": user_id},
    )


async def _tell_removed(
    redis: Redis,
    actor: User,
    board_id: uuid.UUID,
    user_id: uuid.UUID,
    new_owner_id: uuid.UUID | None,
) -> None:
    """After the commit: tell everyone viewing the board who left, and who is the new Owner."""
    if new_owner_id is not None:
        await _tell_role_changed(redis, actor, board_id, new_owner_id, BoardRole.OWNER)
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
