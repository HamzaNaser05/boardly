"""FastAPI dependencies shared by many routers.

`get_current_user` protects an endpoint: add `user: CurrentUserDep` to it, and FastAPI
runs this check before the endpoint. Without a valid token the endpoint never runs.
"""

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.database import SessionDep
from app.core.errors import UnauthorizedError
from app.core.tokens import decode_access_token
from app.models.user import User
from app.services import auth as auth_service

# Reads the "Authorization: Bearer <token>" header. It also adds the "Authorize" button
# to the docs page. auto_error=False: when the header is missing we raise our own 401,
# in our error format.
bearer_scheme = HTTPBearer(auto_error=False)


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
