"""Business rules for accounts: sign-up and log-in now; refresh and log-out later."""

import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import (
    AccountDisabledError,
    EmailTakenError,
    InvalidCredentialsError,
    UnauthorizedError,
)
from app.core.security import DUMMY_PASSWORD_HASH, hash_password, verify_password
from app.models.user import User
from app.repositories.users import create_user, get_user_by_email, get_user_by_id
from app.schemas.auth import LoginRequest
from app.schemas.user import UserCreate

ACCOUNT_DISABLED_MESSAGE = "This account has been deactivated."

# The name of the unique rule on users.email (from the naming rules in models/base.py).
EMAIL_UNIQUE_CONSTRAINT = "uq_users_email"


async def sign_up(session: AsyncSession, data: UserCreate) -> User:
    """Create a new, unverified account (FR-AUTH-01, FR-AUTH-07)."""
    # Upper/lower case does not matter: the email column is citext (FR-AUTH-02).
    if await get_user_by_email(session, data.email) is not None:
        raise EmailTakenError("An account with this email already exists.")

    password_hash = await hash_password(data.password)
    try:
        user = await create_user(
            session, email=data.email, password_hash=password_hash, display_name=data.display_name
        )
        await session.commit()
    except IntegrityError as error:
        # Two sign-ups with the same email at the same moment can both pass the check
        # above. The database's unique rule stops the second one; we give it the same
        # answer as the check would have.
        await session.rollback()
        if EMAIL_UNIQUE_CONSTRAINT in str(error.orig):
            raise EmailTakenError("An account with this email already exists.") from None
        raise
    return user


async def log_in(session: AsyncSession, data: LoginRequest) -> User:
    """Check the email and password, and return the user (FR-AUTH-03).

    The router then makes the access token.
    """
    user = await get_user_by_email(session, data.email)

    # Always check a password, even when the email is unknown (then against a fake
    # hash), so both cases take the same time and give the same answer.
    password_hash = user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    password_ok = await verify_password(password_hash, data.password)

    if user is None or not password_ok:
        raise InvalidCredentialsError("Wrong email or password.")
    if not user.is_active:
        raise AccountDisabledError(ACCOUNT_DISABLED_MESSAGE)
    return user


async def get_active_user(session: AsyncSession, user_id: uuid.UUID) -> User:
    """Return the user a valid token belongs to, if the account still exists and is active.

    Checked on every request, so a deleted or deactivated user is stopped at once,
    even while their token has not expired yet.
    """
    user = await get_user_by_id(session, user_id)
    if user is None:
        raise UnauthorizedError("Your session is no longer valid. Please log in again.")
    if not user.is_active:
        raise AccountDisabledError(ACCOUNT_DISABLED_MESSAGE)
    return user
