"""Auth endpoints: sign-up, log-in, refresh, log-out and email verification.

Auth URLs are actions (/auth/sign-up), the one exception to the plural-noun rule
(see docs/api.md).

The refresh token travels only in a cookie (NFR-SEC-02):
- HttpOnly: page scripts cannot read it, so a script injected into the page (XSS)
  cannot steal it.
- Secure: the browser sends it only over HTTPS (and to http://localhost while
  developing).
- SameSite=Lax: the browser does not send it with requests that other sites start
  in the background.
- Path=/api/v1/auth: the browser sends it only to the auth endpoints, not with
  every request.
"""

from typing import Annotated

from fastapi import APIRouter, Cookie, Response, status

from app.core.database import SessionDep
from app.core.dependencies import ClientIpDep, CurrentUserDep
from app.core.redis import RedisDep
from app.core.tokens import ACCESS_TOKEN_LIFETIME, REFRESH_TOKEN_LIFETIME
from app.schemas.auth import LoginRequest, TokenRead, VerifyEmailRequest
from app.schemas.user import UserCreate, UserRead
from app.services import auth as auth_service
from app.services import verification as verification_service

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE_NAME = "refresh_token"
# The full path of this router (main.py adds /api/v1 in front of /auth).
REFRESH_COOKIE_PATH = "/api/v1/auth"

# Reads the refresh_token cookie; None when the browser sent none.
RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE_NAME)]


def set_refresh_cookie(response: Response, refresh_token: str) -> None:
    """Put the refresh token in the response's cookie. It lasts as long as the token."""
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=int(REFRESH_TOKEN_LIFETIME.total_seconds()),
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=True,
        samesite="lax",
    )


def clear_refresh_cookie(response: Response) -> None:
    """Tell the browser to delete the cookie. Name and path must match how it was set."""
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=True,
        samesite="lax",
    )


def token_read(tokens: auth_service.AuthTokens) -> TokenRead:
    return TokenRead(
        access_token=tokens.access_token,
        expires_in=int(ACCESS_TOKEN_LIFETIME.total_seconds()),
    )


@router.post("/sign-up", status_code=status.HTTP_201_CREATED)
async def sign_up(
    data: UserCreate, session: SessionDep, redis: RedisDep, ip: ClientIpDep
) -> UserRead:
    """Create an account. It starts unverified. Public: visitors are not logged in.

    429 after 5 attempts in a minute from one IP address, or for one email.
    """
    user = await auth_service.sign_up(session, redis, data, ip)
    return UserRead.model_validate(user)


@router.post("/login")
async def log_in(
    data: LoginRequest,
    session: SessionDep,
    redis: RedisDep,
    ip: ClientIpDep,
    response: Response,
) -> TokenRead:
    """Log in with email and password. Public.

    Returns a 15-minute access token, and sets the 7-day refresh token cookie.
    429 after 5 attempts in a minute from one IP address, or for one email.
    """
    tokens = await auth_service.log_in(session, redis, data, ip)
    set_refresh_cookie(response, tokens.refresh_token)
    return token_read(tokens)


@router.post("/refresh")
async def refresh(
    session: SessionDep, response: Response, refresh_token: RefreshCookie = None
) -> TokenRead:
    """Get a new access token with the refresh token cookie. No access token needed.

    The cookie is replaced by a new refresh token every time (rotation).
    """
    tokens = await auth_service.refresh(session, refresh_token)
    set_refresh_cookie(response, tokens.refresh_token)
    return token_read(tokens)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def log_out(
    session: SessionDep, response: Response, refresh_token: RefreshCookie = None
) -> None:
    """Log out: revoke the refresh token and delete the cookie. No access token needed.

    Always answers 204, even when already logged out, so it is safe to call twice.
    """
    await auth_service.log_out(session, refresh_token)
    clear_refresh_cookie(response)


@router.post("/send-verification-email", status_code=status.HTTP_204_NO_CONTENT)
async def send_verification_email(user: CurrentUserDep, redis: RedisDep) -> None:
    """Email the logged-in user a link that verifies their account.

    409 if already verified, 429 if asked less than a minute ago.
    """
    await verification_service.send_verification_email(redis, user)


@router.post("/verify-email", status_code=status.HTTP_204_NO_CONTENT)
async def verify_email(data: VerifyEmailRequest, session: SessionDep, redis: RedisDep) -> None:
    """Use the token from the email link. Public: the link may open in another browser."""
    await verification_service.verify_email(session, redis, data.token)
