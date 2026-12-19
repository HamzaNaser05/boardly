"""Email verification: send the link, and use it (FR-AUTH-08, FR-AUTH-09, FR-AUTH-11)."""

import logging
from datetime import UTC, datetime

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.email import EmailSendError, send_email
from app.core.email_templates import verification_email
from app.core.errors import (
    AlreadyVerifiedError,
    EmailUnavailableError,
    InvalidTokenError,
    TooManyRequestsError,
)
from app.core.tokens import (
    VERIFICATION_TOKEN_LIFETIME,
    hash_verification_token,
    new_verification_token,
)
from app.models.user import User
from app.repositories.users import get_user_by_id
from app.repositories.verification_tokens import (
    clear_cooldown,
    delete_token,
    start_cooldown,
    store_token,
    take_token,
)

logger = logging.getLogger(__name__)

# A user can ask for the email again only after this many seconds (FR-AUTH-11).
RESEND_COOLDOWN_SECONDS = 60

# One message for every bad link (wrong, expired, used), so it does not say which.
INVALID_LINK_MESSAGE = "This link is invalid or has expired. Please ask for a new one."


async def send_verification_email(redis: Redis, user: User) -> None:
    """Email the user a single-use link that verifies their account (FR-AUTH-08)."""
    if user.is_verified:
        raise AlreadyVerifiedError("Your account is already verified.")

    if not await start_cooldown(redis, user.id, RESEND_COOLDOWN_SECONDS):
        raise TooManyRequestsError("Please wait a minute before asking for another email.")

    token = new_verification_token()
    token_hash = hash_verification_token(token)
    await store_token(redis, token_hash, user.id)

    # The expiry shown in the email comes from the same constant Redis uses to delete the
    # token, so what we tell the user is what really happens.
    sent_at = datetime.now(UTC)
    content = verification_email(
        name=user.display_name,
        to_email=user.email,
        link=f"{get_settings().frontend_url}/verify-email?token={token}",
        sent_at=sent_at,
        expires_at=sent_at + VERIFICATION_TOKEN_LIFETIME,
    )
    try:
        await send_email(
            to=user.email, subject=content.subject, text=content.text, html=content.html
        )
    except EmailSendError:
        # The user never got the link, so undo everything: they can try again at once.
        await delete_token(redis, token_hash)
        await clear_cooldown(redis, user.id)
        # The user ID only: never the link or the token (NFR-OBS-02).
        logger.exception(
            "could not send the verification email",
            extra={"data": {"user_id": str(user.id)}},
        )
        raise EmailUnavailableError(
            "We could not send the email. Please try again later."
        ) from None


async def verify_email(session: AsyncSession, redis: Redis, token: str) -> None:
    """Use the link from the email: mark the account verified (FR-AUTH-09)."""
    user_id = await take_token(redis, hash_verification_token(token))
    if user_id is None:
        raise InvalidTokenError(INVALID_LINK_MESSAGE)

    user = await get_user_by_id(session, user_id)
    if user is None:
        # The account was deleted after the email was sent.
        raise InvalidTokenError(INVALID_LINK_MESSAGE)

    # Already verified (e.g. through an earlier link): nothing to change, and the
    # first verified_at stays.
    if not user.is_verified:
        user.is_verified = True
        user.verified_at = datetime.now(UTC)
        await session.commit()
