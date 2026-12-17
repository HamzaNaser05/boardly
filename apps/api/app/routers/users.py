"""User endpoints. For now only "who am I?"."""

from fastapi import APIRouter

from app.core.dependencies import CurrentUserDep
from app.schemas.user import UserRead

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me")
async def read_me(user: CurrentUserDep) -> UserRead:
    """The logged-in user. Needs a valid access token."""
    return UserRead.model_validate(user)
