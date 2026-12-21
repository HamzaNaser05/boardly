"""The boards table: one row per board (see docs/data-model.md)."""

import uuid

from sqlalchemy import ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin

BOARD_TITLE_MAX_LENGTH = 200


class Board(TimestampMixin, Base):
    __tablename__ = "boards"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())

    # The Owner is also stored as an Owner row in user_group_assignments. The two must agree:
    # only the transfer_ownership service function changes them, in one transaction.
    # RESTRICT: a user who still owns a board cannot be deleted. Before deleting an account,
    # the service passes each board to another member (or deletes the board if nobody is
    # left), see FR-BRD-06. CASCADE would silently delete the board together with the user.
    # Indexed, because we look up "the boards this user owns".
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )

    title: Mapped[str] = mapped_column(String(BOARD_TITLE_MAX_LENGTH))
    description: Mapped[str | None] = mapped_column(Text)
