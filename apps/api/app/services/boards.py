"""Business rules for boards (FR-BRD-01, FR-BRD-02, FR-BRD-05)."""

import uuid

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import (
    BOARD_ADMIN_GROUP_KEY,
    BOARD_EDITOR_GROUP_KEY,
    BOARD_OWNER_GROUP_KEY,
    BOARD_VIEWER_GROUP_KEY,
)
from app.core.errors import NotFoundError
from app.models.board import Board
from app.models.user import User
from app.repositories import boards as boards_repo
from app.repositories.permissions import assign_group, get_group_by_key
from app.schemas.board import BoardCreate, BoardListItem, BoardRole
from app.services.permissions import clear_user_permissions

# The built-in board groups, and the role name the API uses for each.
ROLE_BY_GROUP_KEY = {
    BOARD_OWNER_GROUP_KEY: BoardRole.OWNER,
    BOARD_ADMIN_GROUP_KEY: BoardRole.ADMIN,
    BOARD_EDITOR_GROUP_KEY: BoardRole.EDITOR,
    BOARD_VIEWER_GROUP_KEY: BoardRole.VIEWER,
}


async def create_board(session: AsyncSession, redis: Redis, user: User, data: BoardCreate) -> Board:
    """Create a board. The creator becomes its Owner (FR-BRD-01).

    The board and the Owner assignment are saved in one commit: there is never a board
    without an Owner. The Owner is stored twice (boards.owner_id and the assignment) and
    both are written here, so they agree (docs/data-model.md).
    """
    owner_group = await get_group_by_key(session, BOARD_OWNER_GROUP_KEY)
    if owner_group is None:
        # The seed runs when the API starts, so this should never happen.
        raise RuntimeError("The built-in 'board_owner' group is missing: run the seed.")

    board = await boards_repo.add_board(
        session,
        owner_id=user.id,
        title=data.title,
        # An empty description (only spaces) is stored as "no description".
        description=data.description or None,
    )
    await assign_group(session, user_id=user.id, group_id=owner_group.id, board_id=board.id)
    await session.commit()

    # The user's groups changed, so forget what we saved about them (docs/permissions.md).
    await clear_user_permissions(redis, user.id)
    return board


async def list_my_boards(session: AsyncSession, user: User) -> list[BoardListItem]:
    """The boards the user owns or is a member of, with their role on each (FR-BRD-02)."""
    rows = await boards_repo.get_boards_with_role_key(session, user.id)
    return [
        BoardListItem(
            id=board.id,
            owner_id=board.owner_id,
            title=board.title,
            description=board.description,
            created_at=board.created_at,
            updated_at=board.updated_at,
            role=ROLE_BY_GROUP_KEY[group_key],
        )
        for board, group_key in rows
    ]


async def get_board(session: AsyncSession, board_id: uuid.UUID) -> Board:
    """Return the board, or answer 404.

    The permission check has already run. A Super Admin or an Auditor passes it for any
    board ID, so this still has to handle a board that does not exist.
    """
    board = await boards_repo.get_board(session, board_id)
    if board is None:
        raise NotFoundError("Board not found.")
    return board
