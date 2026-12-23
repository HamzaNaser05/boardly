"""The admin list of every board (FR-ADM-10).

Only the list is here. A Super Admin opens, edits and deletes a board like its Owner does, with
the normal board endpoints.
"""

import uuid

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.core.permissions import PermissionKey
from app.models.board import Board
from app.models.user import User
from app.repositories import boards as boards_repo
from app.schemas.admin_board import AdminBoardPage, AdminBoardRead, BoardOwnerRead
from app.services.permissions import get_user_permissions

BOARDS_PER_PAGE = 20


async def get_boards(
    session: AsyncSession,
    redis: Redis,
    actor: User,
    *,
    search: str | None,
    before_id: uuid.UUID | None,
) -> AdminBoardPage:
    """One page of boards, newest first."""
    before = await _get_board(session, before_id) if before_id else None
    # Without user.view, a search by email would let them find out who has which email.
    permissions = await get_user_permissions(session, redis, actor.id)
    # Ask for one more than we send: if it is there, there is another page.
    found = await boards_repo.get_all_boards_with_owner(
        session,
        search=search,
        search_emails=PermissionKey.USER_VIEW in permissions,
        before=before,
        limit=BOARDS_PER_PAGE + 1,
    )
    page = found[:BOARDS_PER_PAGE]

    # One query for all the boards of the page, and not one for each board.
    board_ids = [board.id for board, _ in page]
    member_counts = await boards_repo.count_members(session, board_ids)
    card_counts = await boards_repo.count_cards(session, board_ids)
    return AdminBoardPage(
        boards=[
            AdminBoardRead(
                id=board.id,
                title=board.title,
                created_at=board.created_at,
                owner=BoardOwnerRead.model_validate(owner),
                # A board without any card is not in the answer of the query.
                member_count=member_counts.get(board.id, 0),
                card_count=card_counts.get(board.id, 0),
            )
            for board, owner in page
        ],
        has_more=len(found) > BOARDS_PER_PAGE,
    )


async def _get_board(session: AsyncSession, board_id: uuid.UUID) -> Board:
    board = await boards_repo.get_board(session, board_id)
    if board is None:
        raise NotFoundError("Board not found.")
    return board
