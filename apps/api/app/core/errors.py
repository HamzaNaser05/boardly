"""One error format for the whole API.

Every error response has this shape (see docs/api.md):

    {"error": {"code": "...", "message": "...", "details": ..., "request_id": "..."}}

Services raise our own errors, e.g. `raise NotFoundError("Board not found.")`.
The handlers below turn those, and FastAPI's own errors, into that shape.
"""

import logging
from collections.abc import Mapping
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.request_id import get_request_id

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Base class for errors we raise on purpose. Subclasses set the status and code."""

    status_code = status.HTTP_400_BAD_REQUEST
    code = "bad_request"
    # Extra response headers, if this kind of error needs any.
    headers: Mapping[str, str] | None = None

    def __init__(self, message: str, details: Any = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class UnauthorizedError(AppError):
    """The user is not logged in, or the token is invalid."""

    status_code = status.HTTP_401_UNAUTHORIZED
    code = "unauthorized"
    # The HTTP standard asks a 401 to say how to log in: here, with a Bearer token.
    headers = {"WWW-Authenticate": "Bearer"}


class InvalidCredentialsError(UnauthorizedError):
    """Log-in with a wrong email or password. Both get the same answer."""

    code = "invalid_credentials"


class ForbiddenError(AppError):
    """The user is logged in but lacks the permission."""

    status_code = status.HTTP_403_FORBIDDEN
    code = "forbidden"


class AccountDisabledError(ForbiddenError):
    """The account was deactivated by a Super Admin."""

    code = "account_disabled"


class EmailNotVerifiedError(ForbiddenError):
    """The user must verify their email address before doing this (FR-AUTH-10)."""

    code = "email_not_verified"


class WrongAccountError(ForbiddenError):
    """The invitation was sent to another email address than this account's (FR-COL-05)."""

    code = "wrong_account"


class NotFoundError(AppError):
    """The thing does not exist, or the user may not know it exists."""

    status_code = status.HTTP_404_NOT_FOUND
    code = "not_found"


class ConflictError(AppError):
    """The request clashes with the current state, e.g. a stale card version."""

    status_code = status.HTTP_409_CONFLICT
    code = "conflict"


class EmailTakenError(ConflictError):
    """Sign-up with an email that already has an account (FR-AUTH-02)."""

    code = "email_taken"


class AlreadyVerifiedError(ConflictError):
    """The user asked to verify an account that is already verified."""

    code = "already_verified"


class InvalidTokenError(AppError):
    """A link token (e.g. in a verification email) is wrong, expired or already used."""

    status_code = status.HTTP_400_BAD_REQUEST
    code = "invalid_token"


class TooManyRequestsError(AppError):
    """The user did something again too soon, or too often (FR-AUTH-11, NFR-SEC-04)."""

    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = "too_many_requests"

    def __init__(self, message: str, retry_after_seconds: int | None = None) -> None:
        super().__init__(message)
        if retry_after_seconds is not None:
            # The standard header that tells a program how long to wait.
            self.headers = {"Retry-After": str(retry_after_seconds)}


class EmailUnavailableError(AppError):
    """We could not send an email (the mail server is down or refused it)."""

    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "email_unavailable"


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: Any = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """Build a response in our one error format."""
    body = {
        "error": {
            "code": code,
            "message": message,
            "details": details,
            "request_id": get_request_id(),
        }
    }
    return JSONResponse(status_code=status_code, content=body, headers=headers)


async def handle_app_error(request: Request, exc: Exception) -> JSONResponse:
    """Our own errors (AppError and its subclasses)."""
    assert isinstance(exc, AppError)
    return error_response(exc.status_code, exc.code, exc.message, exc.details, exc.headers)


async def handle_validation_error(request: Request, exc: Exception) -> JSONResponse:
    """Invalid input: wrong type, missing field, too long..."""
    assert isinstance(exc, RequestValidationError)
    # Only the field and the reason. Pydantic also gives the input value,
    # but we leave it out: it could be a password (NFR-OBS-02).
    details = [
        {"field": ".".join(str(part) for part in error["loc"]), "message": error["msg"]}
        for error in exc.errors()
    ]
    return error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "validation_error",
        "Some fields are invalid.",
        details,
    )


async def handle_data_error(request: Request, exc: Exception) -> JSONResponse:
    """PostgreSQL cannot store a value that our schemas let through.

    For example a text with the invisible "zero" character, or a number that is far too big.
    Nothing was saved. It is wrong input and not a bug, so 422 and not 500. We still log it,
    without the value (NFR-OBS-02), in case our own code made it.
    """
    logger.warning("the database refused a value", extra={"data": {"path": request.url.path}})
    return error_response(
        status.HTTP_422_UNPROCESSABLE_CONTENT, "validation_error", "Some fields are invalid."
    )


# Status codes FastAPI raises by itself, e.g. for a URL that does not exist.
HTTP_ERROR_CODES = {
    status.HTTP_404_NOT_FOUND: "not_found",
    status.HTTP_405_METHOD_NOT_ALLOWED: "method_not_allowed",
}


async def handle_http_error(request: Request, exc: Exception) -> JSONResponse:
    """Errors FastAPI raises by itself, e.g. unknown URL (404) or wrong method (405)."""
    assert isinstance(exc, StarletteHTTPException)
    code = HTTP_ERROR_CODES.get(exc.status_code, "http_error")
    message = exc.detail if isinstance(exc.detail, str) else "Request failed."
    # Keep headers such as "Allow" on a 405 response.
    return error_response(exc.status_code, code, message, headers=exc.headers)


def internal_error_response() -> JSONResponse:
    """A bug we did not expect. The user gets a general message, never the details."""
    return error_response(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "internal_error",
        "Something went wrong on our side.",
    )


def register_error_handlers(app: FastAPI) -> None:
    """Connect the handlers above to the app."""
    app.add_exception_handler(AppError, handle_app_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(DataError, handle_data_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_error)
