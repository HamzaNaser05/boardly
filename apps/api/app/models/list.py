"""The lists table: the columns of a board, each holding cards (see docs/data-model.md)."""

import uuid
from decimal import Decimal

from sqlalchemy import ForeignKey, Index, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin

LIST_TITLE_MAX_LENGTH = 200


class List(TimestampMixin, Base):
    __tablename__ = "lists"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())

    # CASCADE: deleting a board deletes its lists (FR-BRD-04).
    board_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("boards.id", ondelete="CASCADE"))

    title: Mapped[str] = mapped_column(String(LIST_TITLE_MAX_LENGTH))

    # Fractional ordering: a list dropped between 1 and 2 gets 1.5, so a move changes one row
    # instead of renumbering all of them. A Numeric without a size has no limit on its
    # digits (a float would run out after about 50 halvings), and the server numbers the
    # items again when two get too close (app/core/positions.py). The server calculates it,
    # the client never sends it.
    position: Mapped[Decimal] = mapped_column(Numeric)

    __table_args__ = (
        # One index for "the lists of this board, in order". It also serves "the lists of this
        # board", so board_id needs no index of its own.
        Index("ix_lists_board_id_position", "board_id", "position"),
        # The id is already unique, so this adds no new rule. A foreign key must point at a
        # unique constraint, and cards point at the pair (id, board_id): see Card.
        UniqueConstraint("id", "board_id", name="uq_lists_id_board_id"),
    )
