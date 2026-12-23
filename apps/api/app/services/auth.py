"""Business rules for accounts: sign-up, log-in, refresh and log-out."""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from redis.asyncio import Redis
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import USER_GROUP_KEY
from app.core.errors import (
    AccountDisabledError,
    EmailTakenError,
    InvalidCredentialsError,
    UnauthorizedError,
)
from app.core.security import DUMMY_PASSWORD_HASH, hash_password, verify_password
from app.core.tokens import (
    REFRESH_TOKEN_LIFETIME,
    create_access_token,
    hash_refresh_token,
    new_refresh_token,
)
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.repositories.permissions import assign_group, get_group_by_key
from app.repositories.refresh_tokens import (
    create_refresh_token,
    get_refresh_token_for_update,
    revoke_all_user_tokens,
)
from app.repositories.users import create_user, get_user_by_email, get_user_by_id
from app.schemas.auth import LoginRequest
from app.schemas.user import UserCreate
from app.services.rate_limits import LOG_IN_LIMIT, SIGN_UP_LIMIT, limit_by_ip_and_email

logger = logging.getLogger(__name__)

ACCOUNT_DISABLED_MESSAGE = "This account has been deactivated."
# One message for every bad refresh token (missing, unknown, expired, used), so the
# answer does not reveal which case it was.
SESSION_ENDED_MESSAGE = "Your session has ended. Please log in again."

# The name of the unique rule on users.email (from the naming rules in models/base.py).
EMAIL_UNIQUE_CONSTRAINT = "uq_users_email"


@dataclass(frozen=True)
class AuthTokens:
    """What a log-in or a refresh gives back: the router puts these in the response."""

    access_token: str
    # The token itself, for the cookie. Only its hash is in the database.
    refresh_token: str


async def sign_up(session: AsyncSession, redis: Redis, data: UserCreate, ip: str) -> User:
    """Create a new, unverified account (FR-AUTH-01, FR-AUTH-07)."""
    await limit_by_ip_and_email(redis, SIGN_UP_LIMIT, ip, data.email)

    # Upper/lower case does not matter: the email column is citext (FR-AUTH-02).
    if await get_user_by_email(session, data.email) is not None:
        raise EmailTakenError("An account with this email already exists.")

    password_hash = await hash_password(data.password)
    try:
        user = await create_user(
            session, email=data.email, password_hash=password_hash, display_name=data.display_name
        )
        # Every account gets the User group. It is saved in the same commit as the account,
        # so nobody is ever left without it.
        user_group = await get_group_by_key(session, USER_GROUP_KEY)
        if user_group is None:
            # The seed runs when the API starts, so this should never happen.
            raise RuntimeError("The built-in 'user' group is missing: run the seed.")
        await assign_group(session, user_id=user.id, group_id=user_group.id)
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


async def log_in(session: AsyncSession, redis: Redis, data: LoginRequest, ip: str) -> AuthTokens:
    """Check the email and password, then give out an access and a refresh token (FR-AUTH-03)."""
    # Before the password check, so a refused attempt learns nothing (NFR-SEC-04).
    await limit_by_ip_and_email(redis, LOG_IN_LIMIT, ip, data.email)

    user = await get_user_by_email(session, data.email)

    # Always check a password, even when the email is unknown (then against a fake
    # hash), so both cases take the same time and give the same answer.
    password_hash = user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    password_ok = await verify_password(password_hash, data.password)

    if user is None or not password_ok:
        raise InvalidCredentialsError("Wrong email or password.")
    if not user.is_active:
        raise AccountDisabledError(ACCOUNT_DISABLED_MESSAGE)

    refresh_token, _ = await _add_refresh_token(session, user.id, datetime.now(UTC))
    await session.commit()
    return AuthTokens(create_access_token(user.id), refresh_token)


async def refresh(session: AsyncSession, refresh_token: str | None) -> AuthTokens:
    """Swap a valid refresh token for a new access token and a new refresh token.

    Rotation (NFR-SEC-03): each refresh token works once. Using it revokes it and
    links it to the new one. If a revoked token comes back, someone may have stolen
    it, so all of the user's tokens are revoked and everyone must log in again.
    """
    if refresh_token is None:
        raise UnauthorizedError(SESSION_ENDED_MESSAGE)

    # Locks the row: a second refresh with the same token waits here until we commit.
    stored = await get_refresh_token_for_update(session, hash_refresh_token(refresh_token))
    if stored is None:
        raise UnauthorizedError(SESSION_ENDED_MESSAGE)

    now = datetime.now(UTC)
    if stored.revoked_at is not None:
        await revoke_all_user_tokens(session, stored.user_id, now)
        await session.commit()
        # The user ID only, never the token (NFR-OBS-02).
        logger.warning(
            "revoked refresh token reused, all the user's tokens revoked",
            extra={"data": {"user_id": str(stored.user_id)}},
        )
        raise UnauthorizedError(SESSION_ENDED_MESSAGE)

    if stored.expires_at <= now:
        raise UnauthorizedError(SESSION_ENDED_MESSAGE)

    # The user exists: deleting a user deletes their tokens (ON DELETE CASCADE).
    user = await get_active_user(session, stored.user_id)

    new_token, new_row = await _add_refresh_token(session, user.id, now)
    stored.revoked_at = now
    stored.replaced_by = new_row.id
    await session.commit()
    return AuthTokens(create_access_token(user.id), new_token)


async def log_out(session: AsyncSession, refresh_token: str | None) -> None:
    """Revoke the refresh token, if there is a valid one (FR-AUTH-05).

    Safe to call many times: with no token, or one that is unknown or already
    revoked, there is nothing to do and it is not an error.
    """
    if refresh_token is None:
        return
    stored = await get_refresh_token_for_update(session, hash_refresh_token(refresh_token))
    if stored is not None and stored.revoked_at is None:
        stored.revoked_at = datetime.now(UTC)
        await session.commit()


async def _add_refresh_token(
    session: AsyncSession, user_id: uuid.UUID, now: datetime
) -> tuple[str, RefreshToken]:
    """Make a new refresh token and save its hash. Returns the token and its row.

    Does not commit: the caller commits together with its other changes.
    """
    token = new_refresh_token()
    row = await create_refresh_token(
        session,
        user_id=user_id,
        token_hash=hash_refresh_token(token),
        expires_at=now + REFRESH_TOKEN_LIFETIME,
    )
    return token, row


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
