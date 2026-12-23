"""The comments table: what people write on a card (see docs/data-model.md)."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.user import User


class Comment(Base):
    __tablename__ = "comments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())

    # Deleting a card deletes its comments. So does deleting its list or its board, because
    # that deletes the card (FR-LST-03, FR-BRD-04).
    card_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cards.id", ondelete="CASCADE"))

    # Null only if the author's account was deleted later: the comment stays, so the
    # conversation on the card still makes sense.
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    # Plain text. The API checks the maximum length (NFR-SEC-07).
    body: Mapped[str] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # Null until the comment is edited: the screen then shows "edited" (FR-CMT-02).
    edited_at: Mapped[datetime | None]

    # For the author's name. Only for reading: author_id is what gets saved.
    # lazy="selectin": a page of comments loads all its authors in ONE more query.
    author: Mapped[User | None] = relationship(lazy="selectin", viewonly=True)

    __table_args__ = (
        # "The comments of this card, newest first", one page at a time (FR-CMT-04). PostgreSQL
        # reads the index backwards for "newest first". The id is there for comments saved at
        # the same moment: they still have a fixed order, so no page repeats or skips one.
        Index("ix_comments_card_id_created_at_id", "card_id", "created_at", "id"),
    )
