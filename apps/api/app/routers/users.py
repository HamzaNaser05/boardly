"""User endpoints: the logged-in user's own profile and settings.

All of them work on the user in the access token, so there is no user ID in the URL:
nobody can reach another user's data.
"""

from fastapi import APIRouter

from app.core.database import SessionDep
from app.core.dependencies import CurrentUserDep
from app.core.redis import RedisDep
from app.schemas.settings import UserSettings, UserSettingsUpdate
from app.schemas.user import CurrentUserRead, UserUpdate
from app.services import users as users_service

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me")
async def read_me(user: CurrentUserDep, session: SessionDep, redis: RedisDep) -> CurrentUserRead:
    """The logged-in user, with their system-wide permissions. Needs a valid access token."""
    return await users_service.read_current_user(session, redis, user)


@router.patch("/me")
async def update_me(
    data: UserUpdate, user: CurrentUserDep, session: SessionDep, redis: RedisDep
) -> CurrentUserRead:
    """Change the display name."""
    user = await users_service.update_display_name(session, redis, user, data.display_name)
    return await users_service.read_current_user(session, redis, user)


@router.get("/me/settings")
async def read_my_settings(user: CurrentUserDep) -> UserSettings:
    """The settings, with defaults for the ones never set."""
    return users_service.read_settings(user)


@router.patch("/me/settings")
async def update_my_settings(
    data: UserSettingsUpdate, user: CurrentUserDep, session: SessionDep
) -> UserSettings:
    """Change only the settings in the body. The others stay as they are."""
    return await users_service.update_settings(session, user, data)
