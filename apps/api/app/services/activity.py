"""Writes every change to the activity log (ADR 0012), for the admin activity page.

Call `log_activity` BEFORE the commit of the change. Then both are saved or neither is, so the
log never misses a change and never shows one that did not happen. (The live event is the
opposite: `publish_event` comes after the commit.)
"""

import uuid
from typing import Any

from pydantic_core import to_jsonable_python
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events import ActivityEvent
from app.repositories.activity_log import add_activity


async def log_activity(
    session: AsyncSession,
    event: ActivityEvent,
    *,
    board_id: uuid.UUID | None,
    actor_id: uuid.UUID,
    payload: dict[str, Any],
) -> None:
    """Add one row to the log. It does not commit: the caller does.

    The payload is often the same as in the live event, with these exceptions:
    - People are only IDs, never names: a deleted account must not leave its name behind.
    - No text of comments: a deleted comment must really be gone.
    - A deleted board, list or card has its title, because nothing else remembers it.
    """
    await add_activity(
        session,
        event=event,
        board_id=board_id,
        actor_id=actor_id,
        # IDs, dates and schemas become plain JSON values.
        payload=to_jsonable_python(payload),
    )
