"""Business rules for the logged-in user's own profile and settings."""

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.permissions import in_order
from app.models.user import User
from app.schemas.settings import UserSettings, UserSettingsUpdate
from app.schemas.user import CurrentUserRead, UserRead
from app.services.board_view import forget_boards_of_user
from app.services.permissions import get_user_permissions


async def read_current_user(session: AsyncSession, redis: Redis, user: User) -> CurrentUserRead:
    """The logged-in user, with the permissions of their system groups."""
    return CurrentUserRead(
        **UserRead.model_validate(user).model_dump(),
        permissions=in_order(await get_user_permissions(session, redis, user.id)),
    )


def read_settings(user: User) -> UserSettings:
    """The user's settings, with the default for every key they never set (FR-SET-03)."""
    return UserSettings.model_validate(user.settings)


async def update_settings(
    session: AsyncSession, user: User, changes: UserSettingsUpdate
) -> UserSettings:
    """Change only the keys the client sent and keep all the others (FR-SET-02)."""
    # exclude_unset: only the keys that were in the request. mode="json": enums as text,
    # because the database column holds JSON.
    sent = changes.model_dump(mode="json", exclude_unset=True)

    # Put the new keys on top of the stored ones, and check the whole result.
    merged = {**user.settings, **sent}
    settings = UserSettings.model_validate(merged)

    # A new dict: SQLAlchemy does not notice changes made inside the old one.
    user.settings = merged
    await session.commit()
    return settings


async def update_display_name(
    session: AsyncSession, redis: Redis, user: User, display_name: str
) -> User:
    """Change the user's display name (FR-AUTH-12)."""
    user.display_name = display_name
    await session.commit()
    await forget_boards_of_user(session, redis, user.id)
    return user
