"""Business rules for board invitations: send, list, revoke, accept (FR-COL-01 to FR-COL-07)."""

import logging
import uuid
from datetime import UTC, datetime

from redis.asyncio import Redis
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.email import EmailSendError, send_email
from app.core.email_templates import invitation_email
from app.core.errors import (
    ConflictError,
    EmailUnavailableError,
    ForbiddenError,
    InvalidTokenError,
    NotFoundError,
    WrongAccountError,
)
from app.core.events import ActivityEvent
from app.core.permissions import PermissionKey
from app.core.tokens import INVITATION_LIFETIME, hash_link_token, new_link_token
from app.models.invitation import InvitationStatus
from app.models.user import User
from app.repositories import invitations as invitations_repo
from app.repositories.permissions import assign_group, is_board_member
from app.repositories.users import get_user_by_email
from app.schemas.board import BoardRole
from app.schemas.invitation import InvitationAccepted, InvitationCreate, InvitationRead
from app.schemas.member import MemberRead
from app.services.activity import log_activity
from app.services.boards import ROLE_BY_GROUP_KEY, get_board, get_role_group
from app.services.events import publish_event
from app.services.permissions import clear_user_permissions, get_user_permissions
from app.services.rate_limits import INVITATION_LIMIT, limit_by_user

logger = logging.getLogger(__name__)

# The database rule that allows one pending invitation per board and email (FR-COL-06).
ONE_PENDING_INDEX = "uq_invitations_board_id_email_pending"
ALREADY_INVITED_MESSAGE = "This person already has a pending invitation to this board."

# One message for every bad link (wrong, expired, revoked, used), so it does not say which.
INVALID_LINK_MESSAGE = "This invitation is invalid or has expired. Please ask for a new one."


async def _check_may_manage(
    session: AsyncSession, redis: Redis, actor: User, board_id: uuid.UUID, role: BoardRole
) -> None:
    """Admin invitations need one more permission, which only the Owner and Super Admins have.

    The router already checked member.manage, which is enough for Editor and Viewer.
    """
    if role is not BoardRole.ADMIN:
        return
    permissions = await get_user_permissions(session, redis, actor.id, board_id)
    if PermissionKey.MEMBER_MANAGE_ADMINS not in permissions:
        raise ForbiddenError("Only the board Owner can send or revoke an Admin invitation.")


async def send_invitation(
    session: AsyncSession, redis: Redis, actor: User, board_id: uuid.UUID, data: InvitationCreate
) -> InvitationRead:
    """Invite someone to the board by email (FR-COL-01, FR-COL-03, FR-COL-04, FR-COL-06).

    The invitation is saved only if the email was sent: add the row, send, then commit. If
    sending fails nothing is saved, so the user can simply try again.
    """
    # A Super Admin passes the permission check for any board ID, so check the board exists.
    board = await get_board(session, board_id)
    await _check_may_manage(session, redis, actor, board_id, data.role)

    invited_user = await get_user_by_email(session, data.email)
    if invited_user is not None and await is_board_member(
        session, user_id=invited_user.id, board_id=board_id
    ):
        raise ConflictError("This person is already a member of this board.")

    # The email and the row use the same moment, so the dates always agree.
    sent_at = datetime.now(UTC)
    expires_at = sent_at + INVITATION_LIFETIME

    # An expired invitation is still stored as pending. Close it to make room for the new one.
    await invitations_repo.revoke_expired_invitation(
        session, board_id=board_id, email=data.email, now=sent_at
    )
    if await invitations_repo.get_pending_invitation(session, board_id=board_id, email=data.email):
        raise ConflictError(ALREADY_INVITED_MESSAGE)

    # Last, so only invitations that would really send an email are counted (NFR-SEC-11).
    await limit_by_user(redis, INVITATION_LIMIT, actor.id)

    group = await get_role_group(session, data.role)

    token = new_link_token()
    # Prepared before the row is added: after a rollback, `actor` and `board` cannot be read.
    actor_id = actor.id
    content = invitation_email(
        inviter_name=actor.display_name,
        to_email=data.email,
        board_title=board.title,
        role=data.role.capitalize(),
        link=f"{get_settings().frontend_url}/accept-invitation?token={token}",
        sent_at=sent_at,
        expires_at=expires_at,
    )
    try:
        invitation = await invitations_repo.create_invitation(
            session,
            board_id=board_id,
            invited_by=actor_id,
            email=data.email,
            group_id=group.id,
            token_hash=hash_link_token(token),
            sent_at=sent_at,
            expires_at=expires_at,
        )
    except IntegrityError as error:
        # Two requests for the same person at the same moment can both pass the check above.
        # The database stops the second one, and it gets the same answer as the check gives.
        await session.rollback()
        if ONE_PENDING_INDEX in str(error.orig):
            raise ConflictError(ALREADY_INVITED_MESSAGE) from None
        raise

    try:
        await send_email(
            to=data.email, subject=content.subject, text=content.text, html=content.html
        )
    except EmailSendError:
        await session.rollback()
        # The IDs are enough to find it: never log the link or the token (NFR-OBS-02).
        logger.exception(
            "could not send the invitation email",
            extra={"data": {"user_id": str(actor_id), "board_id": str(board_id)}},
        )
        raise EmailUnavailableError(
            "We could not send the invitation. Please try again later."
        ) from None
    await session.commit()

    return InvitationRead(
        id=invitation.id,
        email=invitation.email,
        role=data.role,
        invited_by_name=actor.display_name,
        sent_at=sent_at,
        expires_at=expires_at,
        is_expired=False,
    )


async def get_invitations(session: AsyncSession, board_id: uuid.UUID) -> list[InvitationRead]:
    """The pending invitations of the board, the newest first (FR-COL-07).

    Expired ones are included and marked, so an Admin sees why nobody joined.
    """
    await get_board(session, board_id)

    now = datetime.now(UTC)
    rows = await invitations_repo.get_pending_invitations(session, board_id)
    return [
        InvitationRead(
            id=invitation.id,
            email=invitation.email,
            role=ROLE_BY_GROUP_KEY[group_key],
            invited_by_name=inviter_name,
            sent_at=invitation.sent_at,
            expires_at=invitation.expires_at,
            is_expired=invitation.expires_at <= now,
        )
        for invitation, group_key, inviter_name in rows
    ]


async def revoke_invitation(
    session: AsyncSession, redis: Redis, actor: User, board_id: uuid.UUID, invitation_id: uuid.UUID
) -> None:
    """Close a pending invitation, so its link stops working (FR-COL-07).

    One that was accepted or revoked, or that belongs to another board, gets the same 404 as
    one that does not exist.
    """
    found = await invitations_repo.get_pending_invitation_for_update(
        session, board_id=board_id, invitation_id=invitation_id
    )
    if found is None:
        raise NotFoundError("Invitation not found.")
    invitation, group_key = found
    await _check_may_manage(session, redis, actor, board_id, ROLE_BY_GROUP_KEY[group_key])

    invitation.status = InvitationStatus.REVOKED
    invitation.responded_at = datetime.now(UTC)
    await session.commit()


async def accept_invitation(
    session: AsyncSession, redis: Redis, user: User, token: str
) -> InvitationAccepted:
    """Join the board with the link from the email (FR-COL-04, FR-COL-05).

    There is no permission key to check: the user is not a member yet. What gives them the right
    to join is the token together with a verified account that has the invited email (the router
    has already checked "verified"). A refusal changes nothing, so the link still works after it.
    """
    token_hash = hash_link_token(token)
    await invitations_repo.keep_board_of_invitation(session, token_hash)
    found = await invitations_repo.get_pending_invitation_by_token_for_update(session, token_hash)
    now = datetime.now(UTC)
    if found is None or found[0].expires_at <= now:
        raise InvalidTokenError(INVALID_LINK_MESSAGE)
    invitation, group_key = found

    # An email can be forwarded, so the token alone is not enough. Upper/lower case does not
    # matter, as in the database. The message does not say which email was invited.
    if invitation.email.lower() != user.email.lower():
        raise WrongAccountError(
            "This invitation was sent to another email address. Log in with that account."
        )
    if await is_board_member(session, user_id=user.id, board_id=invitation.board_id):
        raise ConflictError("You are already a member of this board.")

    # One commit for both: nobody can join without using up the invitation.
    await assign_group(
        session,
        user_id=user.id,
        group_id=invitation.group_id,
        board_id=invitation.board_id,
        granted_by=invitation.invited_by,
    )
    invitation.status = InvitationStatus.ACCEPTED
    invitation.accepted_by = user.id
    invitation.responded_at = now
    role = ROLE_BY_GROUP_KEY[group_key]
    await log_activity(
        session,
        ActivityEvent.MEMBER_ADDED,
        board_id=invitation.board_id,
        actor_id=user.id,
        payload={"user_id": user.id, "role": role},
    )
    await session.commit()

    # The user's groups changed, so forget what we saved about them (docs/permissions.md).
    await clear_user_permissions(redis, user.id)
    await publish_event(
        redis,
        ActivityEvent.MEMBER_ADDED,
        board_id=invitation.board_id,
        actor_id=user.id,
        # The same as in the list of members: never the email.
        payload={"member": MemberRead(id=user.id, display_name=user.display_name, role=role)},
    )
    return InvitationAccepted(board_id=invitation.board_id, role=role)
