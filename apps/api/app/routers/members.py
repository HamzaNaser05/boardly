"""Board member endpoints: read, change roles, remove, leave (FR-CRD-06, FR-COL-08 to FR-COL-10)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.database import SessionDep
from app.core.dependencies import require_board_permission
from app.core.permissions import PermissionKey
from app.core.redis import RedisDep
from app.models.user import User
from app.schemas.member import MemberRead, MemberUpdate
from app.services import members as members_service

router = APIRouter(prefix="/boards/{board_id}/members", tags=["members"])

# Users who passed the permission check on this board. Adding, changing or removing an Admin
# needs one more permission: the service checks it, because it depends on the member.
CanViewBoard = Annotated[User, Depends(require_board_permission(PermissionKey.BOARD_VIEW))]
CanManageMembers = Annotated[User, Depends(require_board_permission(PermissionKey.MEMBER_MANAGE))]


@router.get("")
async def read_members(
    board_id: uuid.UUID, _: CanViewBoard, session: SessionDep
) -> list[MemberRead]:
    """The members of a board with their roles. A user who cannot see the board gets 404."""
    return await members_service.get_members(session, board_id)


# Before "/{user_id}": FastAPI takes the first route that fits, and "me" is not a user ID.
@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def leave_board(
    board_id: uuid.UUID, user: CanViewBoard, session: SessionDep, redis: RedisDep
) -> None:
    """Leave the board. Every member may, except the Owner (FR-COL-10)."""
    await members_service.leave_board(session, redis, user, board_id)


@router.patch("/{user_id}")
async def change_role(
    board_id: uuid.UUID,
    user_id: uuid.UUID,
    data: MemberUpdate,
    actor: CanManageMembers,
    session: SessionDep,
    redis: RedisDep,
) -> MemberRead:
    """Change the role of a member. Admin, Owner or Super Admin (FR-COL-08).

    Only the Owner or a Super Admin can make someone Admin, or change an Admin. Only a
    Super Admin can change the Owner: the board then passes to somebody else (FR-BRD-06), or 409
    if there is nobody else.
    """
    return await members_service.change_role(session, redis, actor, board_id, user_id, data)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(
    board_id: uuid.UUID,
    user_id: uuid.UUID,
    actor: CanManageMembers,
    session: SessionDep,
    redis: RedisDep,
) -> None:
    """Remove a member, and unassign them from every card of the board (FR-COL-08, FR-COL-09).

    Admin, Owner or Super Admin. Only the Owner or a Super Admin can remove an Admin. Only a
    Super Admin can remove the Owner: the board then passes to somebody else, or is deleted if
    nobody is left (FR-BRD-06).
    """
    await members_service.remove_member(session, redis, actor, board_id, user_id)
