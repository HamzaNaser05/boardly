"""Tests for password hashing (NFR-SEC-01)."""

import pytest

from app.core.security import hash_password, verify_password

pytestmark = pytest.mark.anyio

PASSWORD = "correct horse battery"


async def test_the_hash_is_argon2_and_not_the_password() -> None:
    password_hash = await hash_password(PASSWORD)

    assert password_hash.startswith("$argon2id$")
    assert PASSWORD not in password_hash


async def test_the_same_password_gets_a_different_hash_each_time() -> None:
    # Each hash has its own random salt.
    assert await hash_password(PASSWORD) != await hash_password(PASSWORD)


async def test_the_right_password_matches() -> None:
    assert await verify_password(await hash_password(PASSWORD), PASSWORD) is True


async def test_a_wrong_password_does_not_match() -> None:
    assert await verify_password(await hash_password(PASSWORD), "wrong password") is False


async def test_a_broken_hash_does_not_match() -> None:
    assert await verify_password("not-a-hash", PASSWORD) is False
