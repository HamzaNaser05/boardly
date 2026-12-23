"""Business rules for boards (FR-BRD-01 to FR-BRD-05)."""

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
from app.core.events import ActivityEvent
from app.models.board import Board
from app.models.permission_group import PermissionGroup
from app.models.user import User
from app.repositories import boards as boards_repo
from app.repositories.permissions import assign_group, get_group_by_key
from app.schemas.board import BoardCreate, BoardListItem, BoardRole, BoardUpdate
from app.services.activity import log_activity
from app.services.events import publish_event
from app.services.permissions import clear_user_permissions

# The built-in board groups, and the role name the API uses for each.
ROLE_BY_GROUP_KEY = {
    BOARD_OWNER_GROUP_KEY: BoardRole.OWNER,
    BOARD_ADMIN_GROUP_KEY: BoardRole.ADMIN,
    BOARD_EDITOR_GROUP_KEY: BoardRole.EDITOR,
    BOARD_VIEWER_GROUP_KEY: BoardRole.VIEWER,
}
GROUP_KEY_BY_ROLE = {role: group_key for group_key, role in ROLE_BY_GROUP_KEY.items()}


async def get_role_group(session: AsyncSession, role: BoardRole) -> PermissionGroup:
    """The built-in group that gives this role on a board."""
    group = await get_group_by_key(session, GROUP_KEY_BY_ROLE[role])
    if group is None:
        # The seed runs when the API starts, so this should never happen.
        raise RuntimeError(f"The built-in group for the role '{role}' is missing: run the seed.")
    return group


async def create_board(session: AsyncSession, redis: Redis, user: User, data: BoardCreate) -> Board:
    """Create a board. The creator becomes its Owner (FR-BRD-01).

    The board and the Owner assignment are saved in one commit: there is never a board
    without an Owner. The Owner is stored twice (boards.owner_id and the assignment) and
    both are written here, so they agree (docs/data-model.md).
    """
    owner_group = await get_role_group(session, BoardRole.OWNER)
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


async def update_board(
    session: AsyncSession, redis: Redis, actor: User, board_id: uuid.UUID, data: BoardUpdate
) -> Board:
    """Change the title and/or description (FR-BRD-03).

    Only the fields the client sent are changed. The permission check has already run.
    """
    board = await get_board(session, board_id)
    changes: dict[str, str | None] = {}
    if "title" in data.model_fields_set and data.title is not None:
        board.title = changes["title"] = data.title
    if "description" in data.model_fields_set:
        # null or an empty description (only spaces) means "no description".
        board.description = changes["description"] = data.description or None
    payload = {"changes": changes}
    await log_activity(
        session, ActivityEvent.BOARD_UPDATED, board_id=board_id, actor_id=actor.id, payload=payload
    )
    await session.commit()
    await publish_event(
        redis, ActivityEvent.BOARD_UPDATED, board_id=board_id, actor_id=actor.id, payload=payload
    )
    # updated_at was changed by the database, so read the board again before returning it.
    await session.refresh(board)
    return board


async def delete_board(
    session: AsyncSession, redis: Redis, actor: User, board_id: uuid.UUID
) -> None:
    """Delete the board (FR-BRD-04)."""
    member_ids = await delete_board_without_commit(session, actor, board_id)
    await session.commit()
    await tell_board_deleted(redis, actor, board_id, member_ids)


async def delete_board_without_commit(
    session: AsyncSession, actor: User, board_id: uuid.UUID
) -> list[uuid.UUID]:
    """Before the commit: delete the board and log it. Returns who was a member.

    Separate from delete_board, because deleting an account can delete several boards, and all of
    it has to be in one commit. The caller calls tell_board_deleted after the commit.

    The database deletes its group assignments, lists, cards, comments and invitations with it.
    The activity log stays.
    """
    board = await get_board(session, board_id)
    # Read the members first: after the delete, nobody is linked to the board any more.
    member_ids = await boards_repo.get_board_member_ids(session, board_id)
    await boards_repo.delete_board(session, board)
    await log_activity(
        session,
        ActivityEvent.BOARD_DELETED,
        board_id=board_id,
        actor_id=actor.id,
        payload={"title": board.title},
    )
    return member_ids


async def tell_board_deleted(
    redis: Redis, actor: User, board_id: uuid.UUID, member_ids: list[uuid.UUID]
) -> None:
    """After the commit: forget the permissions we saved for the members, then tell everyone."""
    # Their groups changed, so forget what we saved about them (docs/permissions.md).
    for member_id in member_ids:
        await clear_user_permissions(redis, member_id)
    await publish_event(
        redis,
        ActivityEvent.BOARD_DELETED,
        board_id=board_id,
        actor_id=actor.id,
        payload={},
    )
