"""Business rules for users and their system groups (FR-ADM-04, FR-ADM-06 to FR-ADM-08)."""

import uuid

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
from app.schemas.admin_user import AdminUserPage, AdminUserRead, UserGroupRead
from app.schemas.user import UserRead
from app.services.activity import log_activity
from app.services.permissions import check_actor_has, clear_user_permissions

USERS_PER_PAGE = 20


async def get_users(
    session: AsyncSession, *, search: str | None, before_id: uuid.UUID | None
) -> AdminUserPage:
    """One page of users, newest accounts first (FR-ADM-07)."""
    before = await _get_user(session, before_id) if before_id else None
    # Ask for one more than we send: if it is there, there is another page.
    found = await users_repo.get_users(
        session, search=search, before=before, limit=USERS_PER_PAGE + 1
    )
    users = found[:USERS_PER_PAGE]
    groups = await permissions_repo.get_system_groups_of_users(session, [user.id for user in users])
    return AdminUserPage(
        users=[
            AdminUserRead(
                **UserRead.model_validate(user).model_dump(),
                is_active=user.is_active,
                groups=[UserGroupRead.model_validate(group) for group in groups[user.id]],
            )
            for user in users
        ],
        has_more=len(found) > USERS_PER_PAGE,
    )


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
    if group.key == SUPER_ADMIN_GROUP_KEY and not await permissions_repo.has_other_active_holder(
        session, group_id=group.id, user_id=user.id
    ):
        raise ConflictError("At least one active Super Admin must stay.")

    await permissions_repo.remove_system_group(session, user_id=user.id, group_id=group.id)
    await _save(session, redis, actor, ActivityEvent.GROUP_UNASSIGNED, user, group)


async def _get_user(session: AsyncSession, user_id: uuid.UUID) -> User:
    user = await users_repo.get_user_by_id(session, user_id)
    if user is None:
        raise NotFoundError("User not found.")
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
