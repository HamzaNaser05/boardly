"""Tests for access tokens (NFR-SEC-02) and the JWT_SECRET setting."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from pydantic import ValidationError

from app.core.config import JWT_SECRET_MIN_LENGTH, Settings
from app.core.tokens import (
    ACCESS_TOKEN_LIFETIME,
    create_access_token,
    decode_access_token,
    hash_refresh_token,
    new_refresh_token,
)

# Enough to be safely past the expiry, but not a real wait.
ONE_SECOND = timedelta(seconds=1)


def test_a_new_token_gives_back_the_user_id() -> None:
    user_id = uuid.uuid4()

    assert decode_access_token(create_access_token(user_id)) == user_id


def test_the_token_expires_after_15_minutes() -> None:
    issued_at = datetime(2026, 1, 1, tzinfo=UTC)
    token = create_access_token(uuid.uuid4(), now=issued_at)

    payload = jwt.decode(token, options={"verify_signature": False})
    assert payload["exp"] - payload["iat"] == ACCESS_TOKEN_LIFETIME.total_seconds()


def test_an_expired_token_is_rejected() -> None:
    issued_long_ago = datetime.now(UTC) - ACCESS_TOKEN_LIFETIME - ONE_SECOND
    token = create_access_token(uuid.uuid4(), now=issued_long_ago)

    assert decode_access_token(token) is None


def test_a_token_signed_with_another_key_is_rejected() -> None:
    now = datetime.now(UTC)
    payload = {"sub": str(uuid.uuid4()), "iat": now, "exp": now + ACCESS_TOKEN_LIFETIME}
    token = jwt.encode(payload, "a-different-key-that-is-long-enough!", algorithm="HS256")

    assert decode_access_token(token) is None


def test_a_changed_token_is_rejected() -> None:
    token = create_access_token(uuid.uuid4())
    # Change the last character of the signature.
    changed = token[:-1] + ("A" if token[-1] != "A" else "B")

    assert decode_access_token(changed) is None


@pytest.mark.parametrize("token", ["", "not-a-token", "a.b.c"])
def test_garbage_is_rejected(token: str) -> None:
    assert decode_access_token(token) is None


def test_a_short_jwt_secret_stops_the_app() -> None:
    with pytest.raises(ValidationError, match="jwt_secret"):
        Settings(
            _env_file=None,  # ignore .env: only the values given here
            database_url="postgresql+asyncpg://x",
            redis_url="redis://x",
            jwt_secret="a" * (JWT_SECRET_MIN_LENGTH - 1),
        )


# --- Refresh tokens ----------------------------------------------------------------


def test_every_refresh_token_is_different() -> None:
    assert new_refresh_token() != new_refresh_token()


def test_the_refresh_token_hash_is_sha256_and_always_the_same() -> None:
    token = new_refresh_token()

    hashed = hash_refresh_token(token)

    assert hashed == hash_refresh_token(token)
    assert hashed != token
    assert len(hashed) == 64  # SHA-256: 32 bytes = 64 hex characters
    assert int(hashed, 16) >= 0  # only hex characters
