"""Response bodies for the admin activity log (FR-ADM-09)."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.core.events import ActivityEvent


class ActivityRead(BaseModel):
    """One change: who did what, where and when."""

    # Lets us build it straight from an ActivityLog model object.
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event: ActivityEvent
    # Null for admin events, which belong to no board.
    board_id: uuid.UUID | None
    # Who made the change. Null if that account was deleted later.
    actor_id: uuid.UUID | None
    # What changed. The fields of each event are listed in docs/requirements.md.
    payload: dict[str, Any]
    created_at: datetime


class ActivityPage(BaseModel):
    """Some of the changes, newest first."""

    activities: list[ActivityRead]
    # The log saves only IDs. These are the names of today, by ID: people, boards, lists, cards
    # and groups. Also the board and the user of the filters. A missing ID was deleted.
    names: dict[uuid.UUID, str]
    # True if there are older ones. To get them, send the ID of the last one as `before`.
    has_more: bool
