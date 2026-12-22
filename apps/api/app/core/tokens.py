"""Access tokens and refresh tokens (NFR-SEC-02, NFR-SEC-03, ADR 0005).

Access token: a JWT, a short text holding the user's ID and an expiry time, signed
with our secret key. The server can check the signature and the expiry on its own: if
anyone changes a single character, the signature no longer matches.

Refresh token: a long random text with no meaning of its own. It lives 7 days in an
httpOnly cookie and is used only to get a new access token. The database keeps only
its hash (see the refresh_tokens table).
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import get_settings

ACCESS_TOKEN_LIFETIME = timedelta(minutes=15)
REFRESH_TOKEN_LIFETIME = timedelta(days=7)
# How long the link in a verification email works (FR-AUTH-08).
VERIFICATION_TOKEN_LIFETIME = timedelta(hours=24)
# How long the link in an invitation works (FR-COL-04).
INVITATION_LIFETIME = timedelta(days=7)

# 32 random bytes (256 bits): far too many possibilities to ever guess one.
REFRESH_TOKEN_BYTES = 32

# HS256: signed and checked with the same secret key (JWT_SECRET).
JWT_ALGORITHM = "HS256"


def create_access_token(user_id: uuid.UUID, now: datetime | None = None) -> str:
    """Make a signed access token for this user.

    `now` is only for tests, e.g. to make a token that has already expired.
    """
    issued_at = now or datetime.now(UTC)
    payload = {
        "sub": str(user_id),  # "subject": who the token is for
        "iat": issued_at,  # "issued at"
        "exp": issued_at + ACCESS_TOKEN_LIFETIME,  # "expires": checked by jwt.decode
    }
    secret = get_settings().jwt_secret.get_secret_value()
    return jwt.encode(payload, secret, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> uuid.UUID | None:
    """Return the user ID from a valid token, or None if the token is not valid.

    Not valid: badly formed, signed with another key, expired, or missing a claim.
    """
    secret = get_settings().jwt_secret.get_secret_value()
    try:
        payload = jwt.decode(
            token,
            secret,
            # Only our algorithm. Accepting the one named inside the token would let an
            # attacker pick a weaker one (a well-known JWT attack).
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "iat", "exp"]},
        )
        return uuid.UUID(payload["sub"])
    except (jwt.InvalidTokenError, ValueError):
        # ValueError: "sub" is not a valid UUID.
        return None


def new_refresh_token() -> str:
    """Make a new random refresh token (about 43 URL-safe characters)."""
    return secrets.token_urlsafe(REFRESH_TOKEN_BYTES)


def hash_refresh_token(token: str) -> str:
    """Return the SHA-256 hash of a refresh token, as 64 hex characters.

    Only this hash is stored, so a stolen copy of the database holds no usable tokens.
    A fast hash is fine here, unlike for passwords: the token is fully random, so
    there is no list of likely guesses to try against the hash.
    """
    return hashlib.sha256(token.encode()).hexdigest()


def new_link_token() -> str:
    """Make a new random token for a link in an email (verification or invitation)."""
    return secrets.token_urlsafe(REFRESH_TOKEN_BYTES)


def hash_link_token(token: str) -> str:
    """Return the SHA-256 hash of a link token. We store only this hash (NFR-SEC-10),

    for the same reason as for refresh tokens: a copy of the stored data holds no usable links.
    """
    return hashlib.sha256(token.encode()).hexdigest()
