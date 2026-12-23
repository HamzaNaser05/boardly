"""Admin endpoints for permission groups (FR-ADM-03, FR-ADM-06).

They are not about one board, so only system groups count, and a user without the permission
gets 403: these pages are not secret.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.database import SessionDep
from app.core.dependencies import require_permission
from app.core.permissions import PERMISSION_DESCRIPTIONS, PermissionKey
from app.core.redis import RedisDep
from app.models.user import User
from app.schemas.group import GroupCreate, GroupRead, GroupUpdate, PermissionRead
from app.services import groups as groups_service

router = APIRouter(prefix="/admin", tags=["admin"])

# Each one is a user who passed the permission check.
CanViewGroups = Annotated[User, Depends(require_permission(PermissionKey.GROUP_VIEW))]
CanCreateGroup = Annotated[User, Depends(require_permission(PermissionKey.GROUP_CREATE))]
CanUpdateGroup = Annotated[User, Depends(require_permission(PermissionKey.GROUP_UPDATE))]
CanDeleteGroup = Annotated[User, Depends(require_permission(PermissionKey.GROUP_DELETE))]


@router.get("/permissions")
async def read_permissions(_: CanViewGroups) -> list[PermissionRead]:
    """Every permission, to choose from when making a group. Super Admin or Auditor."""
    return [
        PermissionRead(key=key, description=description)
        for key, description in PERMISSION_DESCRIPTIONS.items()
    ]


@router.get("/groups")
async def read_groups(_: CanViewGroups, session: SessionDep) -> list[GroupRead]:
    """Every group, built-in and custom, with its permissions. Super Admin or Auditor."""
    return await groups_service.get_groups(session)


@router.post("/groups", status_code=status.HTTP_201_CREATED)
async def create_group(
    data: GroupCreate, actor: CanCreateGroup, session: SessionDep, redis: RedisDep
) -> GroupRead:
    """Create a custom system group. Only with permissions the actor has too."""
    return await groups_service.create_group(session, redis, actor, data)


@router.patch("/groups/{group_id}")
async def update_group(
    group_id: uuid.UUID,
    data: GroupUpdate,
    actor: CanUpdateGroup,
    session: SessionDep,
    redis: RedisDep,
) -> GroupRead:
    """Rename a custom group or replace its permissions. 403 for a built-in group."""
    return await groups_service.update_group(session, redis, actor, group_id, data)


@router.delete("/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_group(group_id: uuid.UUID, actor: CanDeleteGroup, session: SessionDep) -> None:
    """Delete a custom group. 409 while somebody still has it, 403 for a built-in group."""
    await groups_service.delete_group(session, actor, group_id)
