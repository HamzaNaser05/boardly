"""The activity_log table: who changed what, and when (see docs/data-model.md, ADR 0012)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Enum, ForeignKey, Index, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.events import ActivityEvent
from app.models.base import Base


class ActivityLog(Base):
    __tablename__ = "activity_log"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())

    # Null for admin events (group.*, user.*), which belong to no board.
    # Not a foreign key, on purpose: the log must still say who deleted a board after the board
    # is gone, and which board every older row was about.
    board_id: Mapped[uuid.UUID | None]

    # Null only if that user was deleted later: the row stays.
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    event: Mapped[ActivityEvent] = mapped_column(
        Enum(
            ActivityEvent,
            name="activity_event",
            values_callable=lambda events: [event.value for event in events],
        )
    )

    # What changed. The fields of each event are listed in docs/requirements.md.
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)

    # clock_timestamp() and not now(): now() is the start of the transaction, so two rows saved
    # together would get the same time, and we would not know which came first.
    created_at: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())

    # The admin page shows the newest first (FR-ADM-09): of everything, of one board, or of one
    # user. The id gives rows of the same moment a fixed order.
    __table_args__ = (
        Index("ix_activity_log_created_at_id", "created_at", "id"),
        Index("ix_activity_log_board_id_created_at_id", "board_id", "created_at", "id"),
        Index("ix_activity_log_actor_id_created_at_id", "actor_id", "created_at", "id"),
    )
