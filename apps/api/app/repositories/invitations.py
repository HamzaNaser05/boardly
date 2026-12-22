"""Database queries for board invitations.

Like every repository, these functions never commit: the service decides when.
"""

import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.invitation import Invitation, InvitationStatus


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
