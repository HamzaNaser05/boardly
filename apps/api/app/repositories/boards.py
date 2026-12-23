"""Database queries for boards.

Like every repository, these functions never commit: the service decides when.
"""

import uuid
from collections.abc import Collection

from sqlalchemy import func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.board import Board
from app.models.card import Card
from app.models.permission_group import PermissionGroup
from app.models.user import User
from app.models.user_group_assignment import UserGroupAssignment


async def add_board(
    session: AsyncSession, *, owner_id: uuid.UUID, title: str, description: str | None
) -> Board:
    """Add a board. flush() runs the INSERT now, so the board gets its id and timestamps."""
    board = Board(owner_id=owner_id, title=title, description=description)
    session.add(board)
    await session.flush()
    return board


async def get_board(session: AsyncSession, board_id: uuid.UUID) -> Board | None:
    """Return the board with this ID, or None."""
    return await session.get(Board, board_id)


async def get_board_for_update(session: AsyncSession, board_id: uuid.UUID) -> Board | None:
    """Like get_board, but locks the row until this transaction ends.

    Another request that asks for the same lock waits, so moves of lists on one board happen
    one after the other.

    key_share=True is a slightly weaker lock (FOR NO KEY UPDATE). Adding a row that points to
    the board, like an invitation, does not have to wait for it, or make it wait. An invitation
    is saved only after its email is sent, so with the full lock nobody could move a list
    during those seconds.
    """
    return await session.scalar(
        select(Board).where(Board.id == board_id).with_for_update(key_share=True)
    )


async def get_board_and_stop_new_members(
    session: AsyncSession, board_id: uuid.UUID
) -> Board | None:
    """Like get_board_for_update, but with the full lock (FOR UPDATE).

    Nobody can add a row that points to the board until this transaction ends. So nobody joins
    while we look at who is left on the board.
    """
    return await session.scalar(
        select(Board)
        .where(Board.id == board_id)
        .with_for_update()
        # If we had to wait, use the values of now, not the ones this session read before.
        .execution_options(populate_existing=True)
    )


async def get_board_member_ids(session: AsyncSession, board_id: uuid.UUID) -> list[uuid.UUID]:
    """Everyone who has a group on this board (the Owner included)."""
    user_ids = await session.scalars(
        select(UserGroupAssignment.user_id)
        .where(UserGroupAssignment.board_id == board_id)
        .distinct()
    )
    return list(user_ids)


async def get_board_ids_of_member(session: AsyncSession, user_id: uuid.UUID) -> list[uuid.UUID]:
    """Every board this user is on (their own boards included)."""
    board_ids = await session.scalars(
        select(UserGroupAssignment.board_id).where(
            UserGroupAssignment.user_id == user_id, UserGroupAssignment.board_id.is_not(None)
        )
    )
    return [board_id for board_id in board_ids if board_id is not None]


async def delete_board(session: AsyncSession, board: Board) -> None:
    """Delete the board. The database deletes its group assignments too (ON DELETE CASCADE)."""
    await session.delete(board)
    await session.flush()


async def get_boards_with_role_key(
    session: AsyncSession, user_id: uuid.UUID
) -> list[tuple[Board, str]]:
    """The boards this user is a member of, with the key of their group on each board.

    A user has one group per board (a database rule), so a board is never listed twice.
    The most recently changed board comes first.
    """
    rows = await session.execute(
        select(Board, PermissionGroup.key)
        .join(UserGroupAssignment, UserGroupAssignment.board_id == Board.id)
        .join(PermissionGroup, PermissionGroup.id == UserGroupAssignment.group_id)
        .where(UserGroupAssignment.user_id == user_id)
        .order_by(Board.updated_at.desc(), Board.id)
    )
    return [(board, group_key) for board, group_key in rows]


async def get_all_boards_with_owner(
    session: AsyncSession,
    *,
    search: str | None,
    search_emails: bool,
    before: Board | None,
    limit: int,
) -> list[tuple[Board, User]]:
    """The newest boards of everyone, or the newest ones older than `before`.

    `search` keeps only the boards with this text in their title or in the name of their Owner,
    in any case. With `search_emails`, also in the email of their Owner.
    """
    query = select(Board, User).join(User, User.id == Board.owner_id)
    if search:
        columns = [Board.title, User.display_name]
        if search_emails:
            columns.append(User.email)
        # autoescape: a % or _ in the search is a normal character, not a wildcard.
        query = query.where(or_(*(column.icontains(search, autoescape=True) for column in columns)))
    if before is not None:
        # The same order as below, so nothing is skipped or repeated.
        query = query.where(
            tuple_(Board.created_at, Board.id) < tuple_(before.created_at, before.id)
        )
    rows = await session.execute(
        query.order_by(Board.created_at.desc(), Board.id.desc()).limit(limit)
    )
    return [(board, owner) for board, owner in rows]


async def count_members(
    session: AsyncSession, board_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """How many members each of these boards has, the Owner included."""
    rows = await session.execute(
        # A user has one group per board (a database rule), so nobody is counted twice.
        select(UserGroupAssignment.board_id, func.count())
        .where(UserGroupAssignment.board_id.in_(board_ids))
        .group_by(UserGroupAssignment.board_id)
    )
    # The column can be null (system groups), but not in these rows.
    return {board_id: count for board_id, count in rows if board_id}


async def count_cards(
    session: AsyncSession, board_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """How many cards each of these boards has. A board without cards is not in the answer."""
    rows = await session.execute(
        select(Card.board_id, func.count())
        .where(Card.board_id.in_(board_ids))
        .group_by(Card.board_id)
    )
    return {board_id: count for board_id, count in rows}
