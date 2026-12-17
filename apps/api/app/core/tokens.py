"""Access tokens: short-lived JWTs (NFR-SEC-02, ADR 0005).

A JWT is a short text holding the user's ID and an expiry time, signed with our
secret key. The server can check the signature and the expiry on its own: if anyone
changes a single character, the signature no longer matches.
"""

import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import get_settings

ACCESS_TOKEN_LIFETIME = timedelta(minutes=15)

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
