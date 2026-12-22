"""Business rules for board members (FR-CRD-06). Managing members comes in M5."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import members as members_repo
from app.schemas.board import BoardRole
from app.schemas.member import MemberRead
from app.services.boards import ROLE_BY_GROUP_KEY, get_board

# The order of the roles in the list: Owner, Admin, Editor, Viewer (as written in BoardRole).
ROLE_ORDER = list(BoardRole)


async def get_members(session: AsyncSession, board_id: uuid.UUID) -> list[MemberRead]:
    """The members of a board: the Owner first, then by role, and by name inside a role."""
    # A Super Admin passes the permission check for any board ID, so check the board exists.
    await get_board(session, board_id)

    rows = await members_repo.get_members_with_role_key(session, board_id)
    members = [
        MemberRead(id=user.id, display_name=user.display_name, role=ROLE_BY_GROUP_KEY[group_key])
        for user, group_key in rows
    ]
    # The rows are already sorted by name, and sorted() keeps that order inside each role.
    return sorted(members, key=lambda member: ROLE_ORDER.index(member.role))
