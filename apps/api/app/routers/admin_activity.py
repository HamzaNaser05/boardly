"""Admin endpoint for the activity log (FR-ADM-09).

Like the other admin pages, only system groups count, and a missing permission gives 403.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.database import SessionDep
from app.core.dependencies import require_permission
from app.core.events import ActivityEvent
from app.core.permissions import PermissionKey
from app.models.user import User
from app.schemas.activity import ActivityPage
from app.services import activity as activity_service

router = APIRouter(prefix="/admin/activity", tags=["admin"])

# A user who passed the permission check.
CanReadActivity = Annotated[User, Depends(require_permission(PermissionKey.ACTIVITY_READ))]


@router.get("")
async def read_activity(
    _: CanReadActivity,
    session: SessionDep,
    board_id: uuid.UUID | None = None,
    actor_id: uuid.UUID | None = None,
    event: ActivityEvent | None = None,
    before: uuid.UUID | None = None,
) -> ActivityPage:
    """Every change on boards, groups and accounts, newest first. Super Admin or Auditor.

    The filters can be combined. `actor_id` is the user who made the change. For older changes,
    send the last ID as `before`, with the same filters.
    """
    return await activity_service.get_activity(
        session, board_id=board_id, actor_id=actor_id, event=event, before_id=before
    )
