"""Board invitation endpoints: send, list, revoke and accept (FR-COL-01 to FR-COL-07)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.database import SessionDep
from app.core.dependencies import (
    VerifiedUserDep,
    require_board_permission,
    require_verified_user,
)
from app.core.permissions import PermissionKey
from app.core.redis import RedisDep
from app.models.user import User
from app.schemas.invitation import (
    InvitationAccept,
    InvitationAccepted,
    InvitationCreate,
    InvitationRead,
)
from app.services import invitations as invitations_service

router = APIRouter(prefix="/boards/{board_id}/invitations", tags=["invitations"])

# Accepting has no board ID in its URL: the person only has the token from the email.
accept_router = APIRouter(prefix="/invitations", tags=["invitations"])

# A user who may invite and remove members. Offering or revoking the Admin role needs one more
# permission: the service checks it, because it depends on the invitation.
CanManageMembers = Annotated[User, Depends(require_board_permission(PermissionKey.MEMBER_MANAGE))]


# Dependencies written here run before the ones in the function, so an unverified user is
# refused before the permission check (docs/permissions.md, "How a request is checked").
@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_verified_user)])
async def send_invitation(
    board_id: uuid.UUID,
    data: InvitationCreate,
    actor: CanManageMembers,
    session: SessionDep,
    redis: RedisDep,
) -> InvitationRead:
    """Invite someone by email. Admin, Owner or Super Admin, with a verified email.

    Only the Owner or a Super Admin can offer the Admin role (FR-COL-01). 409 if the person is
    already a member or already invited. 429 after 20 invitations in an hour. 503 if the
    email cannot be sent: nothing is saved.
    """
    return await invitations_service.send_invitation(session, redis, actor, board_id, data)


@router.get("")
async def read_invitations(
    board_id: uuid.UUID, _: CanManageMembers, session: SessionDep
) -> list[InvitationRead]:
    """The pending invitations of a board. Admin, Owner or Super Admin (FR-COL-07)."""
    return await invitations_service.get_invitations(session, board_id)


@router.delete("/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_invitation(
    board_id: uuid.UUID,
    invitation_id: uuid.UUID,
    actor: CanManageMembers,
    session: SessionDep,
    redis: RedisDep,
) -> None:
    """Revoke a pending invitation. Admin, Owner or Super Admin (FR-COL-07).

    Only the Owner or a Super Admin can revoke one that offers the Admin role.
    """
    await invitations_service.revoke_invitation(session, redis, actor, board_id, invitation_id)


@accept_router.post("/accept")
async def accept_invitation(
    data: InvitationAccept, user: VerifiedUserDep, session: SessionDep, redis: RedisDep
) -> InvitationAccepted:
    """Join a board with the token from the invitation email (FR-COL-05).

    No permission key: the user is not a member yet, and the token is what lets them in. 400 if
    the link does not work (any more). 403 if the account is not verified, or if its email is
    not the invited one. 409 if the user is already a member.
    """
    return await invitations_service.accept_invitation(session, redis, user, data.token)
