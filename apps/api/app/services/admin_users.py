"""Business rules for accounts and their system groups (FR-ADM-02, FR-ADM-04, FR-ADM-06 to 08)."""

import uuid
from datetime import UTC, datetime
from typing import Any

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import SUPER_ADMIN_GROUP_KEY, USER_GROUP_KEY
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.core.events import ActivityEvent
from app.core.permissions import in_order
from app.models.permission_group import GroupScope, PermissionGroup
from app.models.user import User
from app.repositories import groups as groups_repo
from app.repositories import permissions as permissions_repo
from app.repositories import users as users_repo
from app.repositories.refresh_tokens import revoke_all_user_tokens
from app.schemas.admin_user import AdminUserPage, AdminUserRead, UserGroupRead
from app.schemas.user import UserRead, UserUpdate
from app.services.activity import log_activity
from app.services.board_view import forget_boards_of_user
from app.services.members import leave_all_boards_without_commit, tell_left_boards
from app.services.permissions import (
    check_actor_has,
    clear_user_permissions,
    get_user_permissions,
)

USERS_PER_PAGE = 20

USER_NOT_FOUND_MESSAGE = "User not found."


async def get_users(
    session: AsyncSession,
    *,
    search: str | None,
    group_id: uuid.UUID | None,
    before_id: uuid.UUID | None,
) -> AdminUserPage:
    """One page of users, newest accounts first (FR-ADM-07)."""
    before = await _get_user(session, before_id) if before_id else None
    # Ask for one more than we send: if it is there, there is another page.
    found = await users_repo.get_users(
        session, search=search, group_id=group_id, before=before, limit=USERS_PER_PAGE + 1
    )
    users = found[:USERS_PER_PAGE]
    return AdminUserPage(users=await _to_read(session, users), has_more=len(found) > USERS_PER_PAGE)


async def update_user(
    session: AsyncSession, redis: Redis, actor: User, user_id: uuid.UUID, data: UserUpdate
) -> AdminUserRead:
    """Change somebody's display name (FR-ADM-02). The same name changes nothing."""
    user = await _get_user_to_change(session, redis, actor, user_id)
    if data.display_name != user.display_name:
        user.display_name = data.display_name
        # Which field, but not the old or new name: the log has no names of people.
        await _log_user(session, actor, ActivityEvent.USER_UPDATED, user, changed=["display_name"])
        await session.commit()
        await forget_boards_of_user(session, redis, user.id)
    return (await _to_read(session, [user]))[0]


async def deactivate_user(
    session: AsyncSession, redis: Redis, actor: User, user_id: uuid.UUID
) -> AdminUserRead:
    """Block an account: log-in and every request are refused (see services/auth.py).

    Nothing is deleted: their boards, cards, comments and groups stay as they are.
    """
    user = await _get_user_to_block(session, redis, actor, user_id)
    if user.is_active:
        user.is_active = False
        # Without this, their old log-ins would work again after a reactivation.
        await revoke_all_user_tokens(session, user.id, datetime.now(UTC))
        await _log_user(session, actor, ActivityEvent.USER_DEACTIVATED, user)
        await session.commit()
    return (await _to_read(session, [user]))[0]


async def activate_user(
    session: AsyncSession, redis: Redis, actor: User, user_id: uuid.UUID
) -> AdminUserRead:
    """Let a deactivated account log in again."""
    user = await _get_user_to_change(session, redis, actor, user_id)
    if not user.is_active:
        user.is_active = True
        await _log_user(session, actor, ActivityEvent.USER_ACTIVATED, user)
        await session.commit()
    return (await _to_read(session, [user]))[0]


async def delete_user(session: AsyncSession, redis: Redis, actor: User, user_id: uuid.UUID) -> None:
    """Delete an account for ever (FR-ADM-02, FR-BRD-06).

    The boards they own pass to another member, or are deleted if nobody else is on them. Their
    comments and cards stay. Everything is saved in one commit, so nothing is ever half done.
    """
    user = await _get_user_to_block(session, redis, actor, user_id)
    await users_repo.stop_new_links_to_user(session, user_id)
    left_boards = await leave_all_boards_without_commit(session, actor, user_id)
    await _log_user(session, actor, ActivityEvent.USER_DELETED, user)
    await users_repo.delete_user(session, user_id)
    await session.commit()

    await clear_user_permissions(redis, user_id)
    await tell_left_boards(redis, actor, user_id, left_boards)


async def give_group(
    session: AsyncSession, redis: Redis, actor: User, user_id: uuid.UUID, group_id: uuid.UUID
) -> None:
    """Give a user a system group (FR-ADM-04). A group they already have changes nothing."""
    user = await _get_user(session, user_id)
    group = await _get_system_group(session, group_id)
    await _check_actor_has_group_permissions(session, redis, actor, group)
    if await permissions_repo.has_system_group(session, user_id=user.id, group_id=group.id):
        return

    await permissions_repo.assign_group(
        session, user_id=user.id, group_id=group.id, granted_by=actor.id
    )
    await _save(session, redis, actor, ActivityEvent.GROUP_ASSIGNED, user, group)


async def take_group(
    session: AsyncSession, redis: Redis, actor: User, user_id: uuid.UUID, group_id: uuid.UUID
) -> None:
    """Take a system group away from a user (FR-ADM-04)."""
    user = await _get_user(session, user_id)
    group = await _get_system_group(session, group_id)
    await _check_actor_has_group_permissions(session, redis, actor, group)
    if not await permissions_repo.has_system_group(session, user_id=user.id, group_id=group.id):
        raise NotFoundError("This user does not have this group.")

    if group.key == USER_GROUP_KEY:
        # The seed gives it back to everyone each time the API starts.
        raise ForbiddenError("Every account has the User group. It cannot be taken away.")
    if group.key == SUPER_ADMIN_GROUP_KEY:
        await _check_another_super_admin_stays(session, group, user)

    await permissions_repo.remove_system_group(session, user_id=user.id, group_id=group.id)
    await _save(session, redis, actor, ActivityEvent.GROUP_UNASSIGNED, user, group)


async def _get_user(session: AsyncSession, user_id: uuid.UUID) -> User:
    user = await users_repo.get_user_by_id(session, user_id)
    if user is None:
        raise NotFoundError(USER_NOT_FOUND_MESSAGE)
    return user


async def _get_system_group(session: AsyncSession, group_id: uuid.UUID) -> PermissionGroup:
    """The group, locked until we commit, so everyone who gives or takes this group takes turns.

    Without the lock, the last two Super Admins could remove each other at the same moment: each
    request would still see the other one. 404 for a board group: those are given on a board.
    """
    group = await groups_repo.get_group_for_update(session, group_id)
    if group is None or group.scope is not GroupScope.SYSTEM:
        raise NotFoundError("System group not found.")
    return group


async def _lock_super_admin_group(session: AsyncSession) -> PermissionGroup:
    group = await permissions_repo.get_group_by_key(session, SUPER_ADMIN_GROUP_KEY)
    if group is None:
        # The seed runs when the API starts, so this should never happen.
        raise RuntimeError("The built-in Super Admin group is missing: run the seed.")
    return await _get_system_group(session, group.id)


async def _check_another_super_admin_stays(
    session: AsyncSession, super_admin: PermissionGroup, user: User
) -> None:
    """409 if this user is the last active Super Admin (FR-ADM-06). Lock the group first."""
    if not await permissions_repo.has_other_active_holder(
        session, group_id=super_admin.id, user_id=user.id
    ):
        raise ConflictError("At least one active Super Admin must stay.")


async def _get_user_to_change(
    session: AsyncSession, redis: Redis, actor: User, user_id: uuid.UUID
) -> User:
    """The user, locked. 403 if they have a permission that the actor does not have.

    Otherwise someone with only `user.delete` could block a Super Admin.
    """
    user = await users_repo.get_user_for_update(session, user_id)
    if user is None:
        raise NotFoundError(USER_NOT_FOUND_MESSAGE)
    await check_actor_has(
        session,
        redis,
        actor,
        await get_user_permissions(session, redis, user.id),
        message="You cannot change a user who has more permissions than you.",
    )
    return user


async def _get_user_to_block(
    session: AsyncSession, redis: Redis, actor: User, user_id: uuid.UUID
) -> User:
    """Like _get_user_to_change, for deactivating and deleting: not yourself (403), and not the
    last active Super Admin (409, FR-ADM-06)."""
    if user_id == actor.id:
        raise ForbiddenError("You cannot deactivate or delete your own account.")

    # The same lock as for taking the group away (see _get_system_group), so the last two Super
    # Admins cannot disappear at the same moment, whichever way it happens.
    super_admin = await _lock_super_admin_group(session)
    user = await _get_user_to_change(session, redis, actor, user_id)
    if await permissions_repo.has_system_group(session, user_id=user.id, group_id=super_admin.id):
        await _check_another_super_admin_stays(session, super_admin, user)
    return user


async def _to_read(session: AsyncSession, users: list[User]) -> list[AdminUserRead]:
    """The users as an admin sees them, with their system groups."""
    groups = await permissions_repo.get_system_groups_of_users(session, [user.id for user in users])
    return [
        AdminUserRead(
            **UserRead.model_validate(user).model_dump(),
            is_active=user.is_active,
            groups=[UserGroupRead.model_validate(group) for group in groups[user.id]],
        )
        for user in users
    ]


async def _log_user(
    session: AsyncSession, actor: User, event: ActivityEvent, user: User, **details: Any
) -> None:
    """Before the commit: write what happened to this account in the activity log."""
    await log_activity(
        session, event, board_id=None, actor_id=actor.id, payload={"user_id": user.id, **details}
    )


async def _check_actor_has_group_permissions(
    session: AsyncSession, redis: Redis, actor: User, group: PermissionGroup
) -> None:
    keys = (await groups_repo.get_permission_keys_by_group(session)).get(group.id, set())
    await check_actor_has(session, redis, actor, in_order(keys))


async def _save(
    session: AsyncSession,
    redis: Redis,
    actor: User,
    event: ActivityEvent,
    user: User,
    group: PermissionGroup,
) -> None:
    """Log the change, commit both together, then make the new permissions count at once."""
    await log_activity(
        session,
        event,
        board_id=None,
        actor_id=actor.id,
        payload={"user_id": user.id, "group_id": group.id},
    )
    await session.commit()
    await clear_user_permissions(redis, user.id)
