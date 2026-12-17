"""Auth endpoints: sign-up and log-in now; refresh and log-out later.

Auth URLs are actions (/auth/sign-up), the one exception to the plural-noun rule
(see docs/api.md).
"""

from fastapi import APIRouter, status

from app.core.database import SessionDep
from app.core.tokens import ACCESS_TOKEN_LIFETIME, create_access_token
from app.schemas.auth import LoginRequest, TokenRead
from app.schemas.user import UserCreate, UserRead
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/sign-up", status_code=status.HTTP_201_CREATED)
async def sign_up(data: UserCreate, session: SessionDep) -> UserRead:
    """Create an account. It starts unverified. Public: visitors are not logged in."""
    user = await auth_service.sign_up(session, data)
    return UserRead.model_validate(user)


@router.post("/login")
async def log_in(data: LoginRequest, session: SessionDep) -> TokenRead:
    """Log in with email and password. Returns a 15-minute access token. Public."""
    user = await auth_service.log_in(session, data)
    return TokenRead(
        access_token=create_access_token(user.id),
        expires_in=int(ACCESS_TOKEN_LIFETIME.total_seconds()),
    )
