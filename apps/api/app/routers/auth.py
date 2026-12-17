"""Auth endpoints: sign-up now; log-in, refresh and log-out later.

Auth URLs are actions (/auth/sign-up), the one exception to the plural-noun rule
(see docs/api.md).
"""

from fastapi import APIRouter, status

from app.core.database import SessionDep
from app.schemas.user import UserCreate, UserRead
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/sign-up", status_code=status.HTTP_201_CREATED)
async def sign_up(data: UserCreate, session: SessionDep) -> UserRead:
    """Create an account. It starts unverified. Public: visitors are not logged in."""
    user = await auth_service.sign_up(session, data)
    return UserRead.model_validate(user)
