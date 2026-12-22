"""The card_assignees table: which users are assigned to which card (see docs/data-model.md)."""

import uuid

from sqlalchemy import ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class CardAssignee(Base):
    __tablename__ = "card_assignees"

    # The two columns together are the primary key, so a user cannot be assigned to the same
    # card twice. CASCADE: deleting a card, or a user's account, removes the assignment.
    card_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cards.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )

    # "Assignees must be board members" cannot be a database rule (a foreign key cannot point
    # at the partial unique index of user_group_assignments), so the service checks it.
    # The primary key already serves "the assignees of this card". This index serves "the cards
    # of this user", and the cascade when a user is deleted.
    __table_args__ = (Index("ix_card_assignees_user_id", "user_id"),)
