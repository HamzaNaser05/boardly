"""Database queries for the activity log.

Like every repository, these functions never commit: the service decides when.
"""

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events import ActivityEvent
from app.models.activity_log import ActivityLog


async def add_activity(
    session: AsyncSession,
    *,
    event: ActivityEvent,
    board_id: uuid.UUID | None,
    actor_id: uuid.UUID,
    payload: dict[str, Any],
) -> None:
    """Add a row. flush() runs the INSERT now, so rows get their time in the right order."""
    session.add(ActivityLog(event=event, board_id=board_id, actor_id=actor_id, payload=payload))
    await session.flush()
