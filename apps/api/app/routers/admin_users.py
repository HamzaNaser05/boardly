"""Admin endpoints for users and their system groups (FR-ADM-02, FR-ADM-04, FR-ADM-07).

Like the other admin pages, only system groups count, and a missing permission gives 403.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.database import SessionDep
from app.core.dependencies import require_permission
from app.core.permissions import PermissionKey
from app.core.redis import RedisDep
from app.models.user import User
from app.schemas.admin_user import AdminUserPage, AdminUserRead
from app.schemas.user import UserUpdate
from app.services import admin_users as admin_users_service

SEARCH_MAX_LENGTH = 100

router = APIRouter(prefix="/admin/users", tags=["admin"])

# Each one is a user who passed the permission check.
CanViewUsers = Annotated[User, Depends(require_permission(PermissionKey.USER_VIEW))]
CanUpdateUsers = Annotated[User, Depends(require_permission(PermissionKey.USER_UPDATE))]
# The same permission for deactivating, letting back in and deleting.
CanDeleteUsers = Annotated[User, Depends(require_permission(PermissionKey.USER_DELETE))]
CanAssignGroups = Annotated[User, Depends(require_permission(PermissionKey.GROUP_ASSIGN))]


@router.get("")
async def read_users(
    _: CanViewUsers,
    session: SessionDep,
    search: Annotated[str | None, Query(max_length=SEARCH_MAX_LENGTH)] = None,
    group_id: uuid.UUID | None = None,
    before: uuid.UUID | None = None,
) -> AdminUserPage:
    """Users with their system groups, newest accounts first. Super Admin or Auditor.

    `search` looks in names and emails. `group_id` keeps only the users with this system group.
    For older accounts, send the last user ID as `before`.
    """
    return await admin_users_service.get_users(
        session, search=search, group_id=group_id, before_id=before
    )


@router.patch("/{user_id}")
async def update_user(
    user_id: uuid.UUID,
    data: UserUpdate,
    actor: CanUpdateUsers,
    session: SessionDep,
    redis: RedisDep,
) -> AdminUserRead:
    """Change somebody's display name. 403 if they have more permissions than the actor."""
    return await admin_users_service.update_user(session, redis, actor, user_id, data)


@router.post("/{user_id}/deactivate")
async def deactivate_user(
    user_id: uuid.UUID, actor: CanDeleteUsers, session: SessionDep, redis: RedisDep
) -> AdminUserRead:
    """Block an account, without deleting anything. 409 for the last active Super Admin."""
    return await admin_users_service.deactivate_user(session, redis, actor, user_id)


@router.post("/{user_id}/activate")
async def activate_user(
    user_id: uuid.UUID, actor: CanDeleteUsers, session: SessionDep, redis: RedisDep
) -> AdminUserRead:
    """Let a deactivated account log in again."""
    return await admin_users_service.activate_user(session, redis, actor, user_id)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: uuid.UUID, actor: CanDeleteUsers, session: SessionDep, redis: RedisDep
) -> None:
    """Delete an account. Their boards pass to another member, or are deleted if there is none.

    The "are you sure?" step is in the web app. The API deletes at once.
    """
    await admin_users_service.delete_user(session, redis, actor, user_id)


@router.put("/{user_id}/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def give_group(
    user_id: uuid.UUID,
    group_id: uuid.UUID,
    actor: CanAssignGroups,
    session: SessionDep,
    redis: RedisDep,
) -> None:
    """Give a user a system group. Only with permissions the actor has too."""
    await admin_users_service.give_group(session, redis, actor, user_id, group_id)


@router.delete("/{user_id}/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def take_group(
    user_id: uuid.UUID,
    group_id: uuid.UUID,
    actor: CanAssignGroups,
    session: SessionDep,
    redis: RedisDep,
) -> None:
    """Take a system group away. 409 for the last active Super Admin."""
    await admin_users_service.take_group(session, redis, actor, user_id, group_id)
