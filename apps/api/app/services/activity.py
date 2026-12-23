"""Writes every change to the activity log (ADR 0012), and reads it for the admin page.

Call `log_activity` BEFORE the commit of the change. Then both are saved or neither is, so the
log never misses a change and never shows one that did not happen. (The live event is the
opposite: `publish_event` comes after the commit.)
"""

import uuid
from typing import Any

from pydantic_core import to_jsonable_python
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.core.events import ActivityEvent
from app.models.activity_log import ActivityLog
from app.repositories import activity_log as activity_repo
from app.schemas.activity import ActivityPage, ActivityRead

ACTIVITIES_PER_PAGE = 50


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
    await activity_repo.add_activity(
        session,
        event=event,
        board_id=board_id,
        actor_id=actor_id,
        # IDs, dates and schemas become plain JSON values.
        payload=to_jsonable_python(payload),
    )


async def get_activity(
    session: AsyncSession,
    *,
    board_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    event: ActivityEvent | None,
    before_id: uuid.UUID | None,
) -> ActivityPage:
    """One page of the log, newest first (FR-ADM-09)."""
    before = await _get_row(session, before_id) if before_id else None
    # Ask for one more than we send: if it is there, there is another page.
    found = await activity_repo.get_activities(
        session,
        board_id=board_id,
        actor_id=actor_id,
        event=event,
        before=before,
        limit=ACTIVITIES_PER_PAGE + 1,
    )
    rows = found[:ACTIVITIES_PER_PAGE]
    return ActivityPage(
        activities=[ActivityRead.model_validate(row) for row in rows],
        names=await _get_names(session, rows, board_id=board_id, actor_id=actor_id),
        has_more=len(found) > ACTIVITIES_PER_PAGE,
    )


async def _get_row(session: AsyncSession, activity_id: uuid.UUID) -> ActivityLog:
    row = await activity_repo.get_activity_by_id(session, activity_id)
    if row is None:
        raise NotFoundError("Activity not found.")
    return row


async def _get_names(
    session: AsyncSession,
    rows: list[ActivityLog],
    *,
    board_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
) -> dict[uuid.UUID, str]:
    """The names of today for every ID in these rows, and the last title of deleted boards.

    Also of the board and the user in the filters: the page shows them, even without any row.
    """
    board_ids = {id_ for id_ in [board_id, *(row.board_id for row in rows)] if id_}
    ids = board_ids | {id_ for id_ in [actor_id, *(row.actor_id for row in rows)] if id_}
    for row in rows:
        # "card_id", "user_id", "from_list_id"... Some can be null, like "after_card_id".
        ids |= {uuid.UUID(id_) for key, id_ in row.payload.items() if key.endswith("_id") and id_}

    names = await activity_repo.get_names(session, ids)
    deleted_boards = board_ids - names.keys()
    if deleted_boards:
        names |= await activity_repo.get_deleted_board_titles(session, deleted_boards)
    return names
