"""Database queries for board invitations.

Like every repository, these functions never commit: the service decides when.
"""

import uuid
from datetime import datetime

from sqlalchemy import ColumnElement, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.board import Board
from app.models.invitation import Invitation, InvitationStatus
from app.models.permission_group import PermissionGroup
from app.models.user import User


async def create_invitation(
    session: AsyncSession,
    *,
    board_id: uuid.UUID,
    invited_by: uuid.UUID,
    email: str,
    group_id: uuid.UUID,
    token_hash: str,
    sent_at: datetime,
    expires_at: datetime,
) -> Invitation:
    """Add a pending invitation. flush() runs the INSERT now, so the row gets its id.

    Raises IntegrityError if this email already has a pending invitation to this board.
    """
    invitation = Invitation(
        board_id=board_id,
        invited_by=invited_by,
        email=email,
        group_id=group_id,
        token_hash=token_hash,
        sent_at=sent_at,
        expires_at=expires_at,
    )
    session.add(invitation)
    await session.flush()
    return invitation


async def get_pending_invitation(
    session: AsyncSession, *, board_id: uuid.UUID, email: str
) -> Invitation | None:
    """The pending invitation of this email to this board, or None. It may have expired."""
    return await session.scalar(
        select(Invitation).where(
            Invitation.board_id == board_id,
            Invitation.email == email,
            Invitation.status == InvitationStatus.PENDING,
        )
    )


async def revoke_expired_invitation(
    session: AsyncSession, *, board_id: uuid.UUID, email: str, now: datetime
) -> None:
    """Close this email's pending invitation to this board, if it has expired.

    An expired invitation is still stored as "pending", so it would stop a new one. Call this
    before inviting someone. An invitation that still works is not touched.
    """
    await session.execute(
        update(Invitation)
        .where(
            Invitation.board_id == board_id,
            Invitation.email == email,
            Invitation.status == InvitationStatus.PENDING,
            Invitation.expires_at <= now,
        )
        .values(status=InvitationStatus.REVOKED, responded_at=now)
    )


async def get_pending_invitations(
    session: AsyncSession, board_id: uuid.UUID
) -> list[tuple[Invitation, str, str | None]]:
    """The pending invitations of a board, the newest first. Expired ones are included.

    Each comes with the key of the group it offers, and the name of the user who sent it (None
    if that user was deleted: that is why it is an outer join).
    """
    rows = await session.execute(
        select(Invitation, PermissionGroup.key, User.display_name)
        .join(PermissionGroup, PermissionGroup.id == Invitation.group_id)
        .outerjoin(User, User.id == Invitation.invited_by)
        .where(Invitation.board_id == board_id, Invitation.status == InvitationStatus.PENDING)
        .order_by(Invitation.sent_at.desc(), Invitation.id)
    )
    return [(invitation, group_key, name) for invitation, group_key, name in rows]


async def get_pending_invitation_for_update(
    session: AsyncSession, *, board_id: uuid.UUID, invitation_id: uuid.UUID
) -> tuple[Invitation, str] | None:
    """A pending invitation of this board, locked, with the key of the group it offers."""
    return await _lock_pending(
        session, Invitation.id == invitation_id, Invitation.board_id == board_id
    )


async def keep_board_of_invitation(session: AsyncSession, token_hash: str) -> None:
    """Make sure the board of this invitation is not deleted until this transaction ends.

    Deleting a board locks the board first and then its invitations. Accepting must use the
    same order: with the opposite order, each could hold what the other one waits for.
    """
    await session.execute(
        select(Board.id)
        .join(Invitation, Invitation.board_id == Board.id)
        .where(Invitation.token_hash == token_hash)
        # FOR KEY SHARE: the weakest lock. It only stops the board from being deleted.
        .with_for_update(read=True, key_share=True, of=Board)
    )


async def get_pending_invitation_by_token_for_update(
    session: AsyncSession, token_hash: str
) -> tuple[Invitation, str] | None:
    """The pending invitation with this token, locked, with the key of the group it offers.

    It may have expired: the service checks that.
    """
    return await _lock_pending(session, Invitation.token_hash == token_hash)


async def _lock_pending(
    session: AsyncSession, *conditions: ColumnElement[bool]
) -> tuple[Invitation, str] | None:
    """Find one pending invitation and lock it until this transaction ends, or return None.

    So it cannot be accepted twice, or accepted and revoked, at the same moment: the second
    request waits, and then the invitation is not pending any more.
    """
    row = (
        await session.execute(
            select(Invitation, PermissionGroup.key)
            .join(PermissionGroup, PermissionGroup.id == Invitation.group_id)
            .where(Invitation.status == InvitationStatus.PENDING, *conditions)
            # Lock the invitation only, not the group: every invitation shares the groups.
            .with_for_update(of=Invitation)
        )
    ).one_or_none()
    return None if row is None else (row[0], row[1])
