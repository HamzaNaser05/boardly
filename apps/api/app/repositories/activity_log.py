"""Database queries for the activity log.

Like every repository, these functions never commit: the service decides when.
"""

import uuid
from collections.abc import Collection
from typing import Any

from sqlalchemy import select, tuple_, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.events import ActivityEvent
from app.models.activity_log import ActivityLog
from app.models.board import Board
from app.models.card import Card
from app.models.list import List
from app.models.permission_group import PermissionGroup
from app.models.user import User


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


async def get_activity_by_id(session: AsyncSession, activity_id: uuid.UUID) -> ActivityLog | None:
    """Return the row with this ID, or None."""
    return await session.get(ActivityLog, activity_id)


async def get_activities(
    session: AsyncSession,
    *,
    board_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    event: ActivityEvent | None,
    before: ActivityLog | None,
    limit: int,
) -> list[ActivityLog]:
    """The newest rows, or the newest ones older than `before`. A filter that is None is off."""
    query = select(ActivityLog)
    if board_id is not None:
        query = query.where(ActivityLog.board_id == board_id)
    if actor_id is not None:
        query = query.where(ActivityLog.actor_id == actor_id)
    if event is not None:
        query = query.where(ActivityLog.event == event)
    if before is not None:
        # The same order as below, so nothing is skipped or repeated.
        query = query.where(
            tuple_(ActivityLog.created_at, ActivityLog.id) < tuple_(before.created_at, before.id)
        )
    activities = await session.scalars(
        query.order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc()).limit(limit)
    )
    return list(activities)


async def get_names(session: AsyncSession, ids: Collection[uuid.UUID]) -> dict[uuid.UUID, str]:
    """The name or title of everything with one of these IDs, in one query.

    An ID is never used twice, not even in two tables, so we can look in all of them together.
    """
    rows = await session.execute(
        union_all(
            select(User.id, User.display_name).where(User.id.in_(ids)),
            select(Board.id, Board.title).where(Board.id.in_(ids)),
            select(List.id, List.title).where(List.id.in_(ids)),
            select(Card.id, Card.title).where(Card.id.in_(ids)),
            select(PermissionGroup.id, PermissionGroup.name).where(PermissionGroup.id.in_(ids)),
        )
    )
    return {id_: name for id_, name in rows}


async def get_deleted_board_titles(
    session: AsyncSession, board_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, str]:
    """The last title of the boards that were deleted: only the log still knows it."""
    rows = await session.execute(
        select(ActivityLog.board_id, ActivityLog.payload["title"].astext).where(
            ActivityLog.board_id.in_(board_ids),
            ActivityLog.event == ActivityEvent.BOARD_DELETED,
        )
    )
    return {board_id: title for board_id, title in rows}
