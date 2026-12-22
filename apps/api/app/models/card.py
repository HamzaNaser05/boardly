"""The cards table: the cards inside a list (see docs/data-model.md)."""

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import ForeignKeyConstraint, Index, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.user import User

CARD_TITLE_MAX_LENGTH = 200


class Card(TimestampMixin, Base):
    __tablename__ = "cards"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())

    # board_id is a copy of the board of the list: the permission checks and the board view
    # ask for "the cards of this board" without a join. One foreign key on the pair
    # (list_id, board_id) makes the database refuse a card whose board is not the board of
    # its list, so the copy can never disagree. It also means the board exists.
    # CASCADE: deleting a list deletes its cards (FR-LST-03), and deleting a board deletes its
    # lists and so their cards (FR-BRD-04).
    list_id: Mapped[uuid.UUID]
    board_id: Mapped[uuid.UUID]

    title: Mapped[str] = mapped_column(String(CARD_TITLE_MAX_LENGTH))
    description: Mapped[str | None] = mapped_column(Text)

    # A day with no time (a date, not a timestamp), so it shows the same in every time zone.
    due_date: Mapped[date | None]

    # Fractional ordering inside the list, calculated by the server (see List.position).
    position: Mapped[Decimal] = mapped_column(Numeric)

    # Starts at 1 and goes up by 1 on every update. An update that carries an old version is
    # refused with 409 (FR-CRD-08).
    version: Mapped[int] = mapped_column(server_default="1")

    # The users assigned to this card, by name. Only for reading: assigning and unassigning
    # write to the card_assignees table directly (app/repositories/card_assignees.py).
    # lazy="selectin": loading many cards loads all their assignees in ONE more query, not one
    # query per card. (A lazy load cannot run inside an async request.)
    assignees: Mapped[list[User]] = relationship(
        secondary="card_assignees",
        order_by="(User.display_name, User.id)",
        lazy="selectin",
        viewonly=True,
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["list_id", "board_id"], ["lists.id", "lists.board_id"], ondelete="CASCADE"
        ),
        # One index for "the cards of this list, in order". It also serves "the cards of this
        # list", so list_id needs no index of its own.
        Index("ix_cards_list_id_position", "list_id", "position"),
        # "All the cards of this board", for the board view.
        Index("ix_cards_board_id", "board_id"),
    )
