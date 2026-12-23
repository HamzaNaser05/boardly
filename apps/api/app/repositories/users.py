"""Database queries for users. Only repositories talk to the database.

These functions never commit: the service that calls them decides when the work is
complete and commits once, so several changes are saved together or not at all.
"""

import uuid

from sqlalchemy import delete, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.models.user_group_assignment import UserGroupAssignment


async def create_user(
    session: AsyncSession, *, email: str, password_hash: str, display_name: str
) -> User:
    """Add a new user and send the INSERT to the database.

    flush() runs the INSERT now (without committing), so PostgreSQL fills in the id,
    defaults and timestamps, and a duplicate email fails here with an IntegrityError.
    """
    user = User(email=email, password_hash=password_hash, display_name=display_name)
    session.add(user)
    await session.flush()
    return user


async def get_user_by_id(session: AsyncSession, user_id: uuid.UUID) -> User | None:
    """Return the user with this ID, or None."""
    return await session.get(User, user_id)


async def get_user_for_update(session: AsyncSession, user_id: uuid.UUID) -> User | None:
    """Return the user and lock the row, so two changes of one account take turns."""
    return await session.scalar(
        select(User)
        .where(User.id == user_id)
        # key_share: the weaker lock. Others can still add rows that point to this user.
        .with_for_update(key_share=True)
        # Read the row again, also if this session already holds the user.
        .execution_options(populate_existing=True)
    )


async def stop_new_links_to_user(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Take the full lock (FOR UPDATE), before the user is deleted.

    Nobody can add a row that points to the user until this transaction ends. So they cannot
    create or join a board after we looked at their boards.
    """
    await session.execute(select(User.id).where(User.id == user_id).with_for_update())


async def delete_user(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Delete the account.

    The database also deletes their groups, card assignments and refresh tokens, and empties the
    author of their comments, log rows and invitations. It refuses while they still own a board.
    """
    await session.execute(delete(User).where(User.id == user_id))


async def get_user_by_email(session: AsyncSession, email: str) -> User | None:
    """Return the user with this email, or None. Upper/lower case does not matter (citext)."""
    return await session.scalar(select(User).where(User.email == email))


async def get_users(
    session: AsyncSession,
    *,
    search: str | None,
    group_id: uuid.UUID | None,
    before: User | None,
    limit: int,
) -> list[User]:
    """The newest accounts, or the newest ones older than `before`.

    `search` keeps only the users with this text in their name or email, in any case.
    `group_id` keeps only the users who have this group for the whole app, not on one board.
    """
    query = select(User)
    if search:
        # autoescape: a % or _ in the search is a normal character, not a wildcard.
        query = query.where(
            or_(
                User.display_name.icontains(search, autoescape=True),
                User.email.icontains(search, autoescape=True),
            )
        )
    if group_id is not None:
        holders = select(UserGroupAssignment.user_id).where(
            UserGroupAssignment.group_id == group_id, UserGroupAssignment.board_id.is_(None)
        )
        query = query.where(User.id.in_(holders))
    if before is not None:
        # The same order as below, so nothing is skipped or repeated.
        query = query.where(tuple_(User.created_at, User.id) < tuple_(before.created_at, before.id))
    users = await session.scalars(
        query.order_by(User.created_at.desc(), User.id.desc()).limit(limit)
    )
    return list(users)
