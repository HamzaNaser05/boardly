"""The message sent live when a board changes (FR-RT-04, FR-RT-05)."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.core.events import ActivityEvent


class BoardEvent(BaseModel):
    """One change on one board. Every event has this shape; only the payload differs."""

    event: ActivityEvent
    board_id: uuid.UUID
    # The user who made the change.
    actor_id: uuid.UUID
    created_at: datetime
    # What changed. The fields of each event are listed in docs/requirements.md.
    payload: dict[str, Any]
