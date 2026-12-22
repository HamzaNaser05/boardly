"""The invitations table: people invited to a board by email (see docs/data-model.md)."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Enum, ForeignKey, Index, Text, func, text
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class InvitationStatus(enum.StrEnum):
    """There is no "expired": a pending invitation whose expires_at has passed counts as
    expired. A stored status would need a job that keeps changing rows as time passes.
    """

    PENDING = "pending"
    ACCEPTED = "accepted"
    REVOKED = "revoked"


class Invitation(Base):
    __tablename__ = "invitations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())

    # When the board is deleted, PostgreSQL deletes its invitations too (FR-BRD-04). Indexed, so
    # that this delete does not have to read the whole table.
    board_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("boards.id", ondelete="CASCADE"), index=True
    )

    # Null only if that user was deleted later: the invitation stays.
    invited_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    # An email and not a user, because the person may not have an account yet.
    # citext: upper/lower case does not matter, as for users.email.
    email: Mapped[str] = mapped_column(CITEXT)

    # The role offered: Admin, Editor or Viewer, never Owner (checked in the service).
    # RESTRICT: a group that an invitation offers cannot be deleted.
    group_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("permission_groups.id", ondelete="RESTRICT")
    )

    # SHA-256 of the token in the link. The token itself is never stored (NFR-SEC-10).
    # The unique rule also gives the index we use to find an invitation by its token.
    token_hash: Mapped[str] = mapped_column(Text, unique=True)

    status: Mapped[InvitationStatus] = mapped_column(
        Enum(
            InvitationStatus,
            name="invitation_status",
            values_callable=lambda status: [s.value for s in status],
        ),
        server_default=InvitationStatus.PENDING.value,
    )

    # The email shows both, so the service sets them together, from the same moment.
    sent_at: Mapped[datetime]
    expires_at: Mapped[datetime]

    # Null until someone accepts, and null again if that user is deleted.
    accepted_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    # When it was closed: accepted or revoked. Null while pending.
    responded_at: Mapped[datetime | None]

    __table_args__ = (
        # One pending invitation per person on a board (FR-COL-06), also when two requests
        # arrive at the same moment. Only pending rows count, so someone whose invitation was
        # accepted or revoked can be invited again.
        Index(
            "uq_invitations_board_id_email_pending",
            "board_id",
            "email",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
    )
