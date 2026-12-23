"""FastAPI dependencies shared by many routers.

`get_current_user` protects an endpoint: add `user: CurrentUserDep` to it, and FastAPI
runs this check before the endpoint. Without a valid token the endpoint never runs.

`require_permission` and `require_board_permission` go one step further: they also check
that the user has a permission key (docs/permissions.md). Every endpoint uses one of them,
and always asks for a permission key, never for a role name (NFR-SEC-05).
"""

import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.database import SessionDep
from app.core.errors import (
    EmailNotVerifiedError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
)
from app.core.permissions import PermissionKey
from app.core.redis import RedisDep
from app.core.tokens import decode_access_token
from app.models.user import User
from app.services import auth as auth_service
from app.services.permissions import get_user_permissions

# Reads the "Authorization: Bearer <token>" header. It also adds the "Authorize" button
# to the docs page. auto_error=False: when the header is missing we raise our own 401,
# in our error format.
bearer_scheme = HTTPBearer(auto_error=False)


def get_client_ip(request: Request) -> str:
    """The network address of the visitor, for the rate limits (NFR-SEC-04).

    Requests come through a proxy (Vite, while developing), so the API would only see the
    proxy's address. The proxy adds the visitor's address in the X-Forwarded-For header, and
    uvicorn puts it in `request.client`, but only if the request comes from a proxy it trusts
    (FORWARDED_ALLOW_IPS, by default this computer). Never read the header here: anybody can
    write anything in it.
    """
    return request.client.host if request.client else "unknown"


ClientIpDep = Annotated[str, Depends(get_client_ip)]


async def get_current_user(
    request: Request,
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> User:
    """Return the logged-in user, or answer 401 (or 403 for a deactivated account)."""
    if credentials is None:
        raise UnauthorizedError("Please log in.")

    user_id = decode_access_token(credentials.credentials)
    if user_id is None:
        raise UnauthorizedError("Your session is invalid or has expired. Please log in again.")

    user = await auth_service.get_active_user(session, user_id)

    # The request log line (see core/middleware.py) picks this up. Only the ID is
    # logged, never the token.
    request.state.user_id = str(user.id)
    return user


# Use this as a parameter type in a router: `user: CurrentUserDep`.
CurrentUserDep = Annotated[User, Depends(get_current_user)]


async def require_verified_user(user: CurrentUserDep) -> User:
    """Only a user with a verified email may send or accept invitations (FR-AUTH-10)."""
    if not user.is_verified:
        raise EmailNotVerifiedError("Please verify your email address first.")
    return user


# Like CurrentUserDep, but only for users with a verified email.
VerifiedUserDep = Annotated[User, Depends(require_verified_user)]


def require_permission(key: PermissionKey) -> Callable[..., Awaitable[User]]:
    """For pages that are not about one board, like the admin pages.

    Only the user's system groups count here. Answers 401 if not logged in, and 403 if the
    user lacks the permission (these pages are not secret). Use it like this:

        user: Annotated[User, Depends(require_permission(PermissionKey.GROUP_VIEW))]
    """

    async def check(user: CurrentUserDep, session: SessionDep, redis: RedisDep) -> User:
        permissions = await get_user_permissions(session, redis, user.id)
        if key not in permissions:
            raise ForbiddenError("You do not have permission to do this.")
        return user

    return check


def require_board_permission(key: PermissionKey) -> Callable[..., Awaitable[User]]:
    """For endpoints with a {board_id} in the URL.

    Counts the user's system groups and their group on that board. Answers:
    - 401 if not logged in.
    - 404 if the user cannot even read the board (not a member, and no system group that
      reads boards). A board that does not exist gets the same answer, so nobody can use
      this to find out which boards exist.
    - 403 if the user can read the board but lacks this permission (a Viewer deleting a card).
    """

    # The parameter name board_id makes FastAPI take the value from the URL path.
    async def check(
        board_id: uuid.UUID, user: CurrentUserDep, session: SessionDep, redis: RedisDep
    ) -> User:
        permissions = await get_user_permissions(session, redis, user.id, board_id)
        # Every member can view the board (even a Viewer), so no board.view means "not a member".
        if PermissionKey.BOARD_VIEW not in permissions:
            raise NotFoundError("Board not found.")
        if key not in permissions:
            raise ForbiddenError("You do not have permission to do this.")
        return user

    return check
