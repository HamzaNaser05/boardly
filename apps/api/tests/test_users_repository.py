"""Tests for the users table and its repository (FR-AUTH-02, FR-SET-01)."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.repositories.users import create_user, get_user_by_email, get_user_by_id

pytestmark = pytest.mark.anyio

# Not a real hash: hashing comes with sign-up. The table only stores text.
FAKE_PASSWORD_HASH = "not-a-real-hash"


async def make_user(session: AsyncSession, email: str = "hamza@example.com") -> User:
    return await create_user(
        session, email=email, password_hash=FAKE_PASSWORD_HASH, display_name="Hamza"
    )


async def test_a_new_user_gets_an_id_and_the_defaults(db_session: AsyncSession) -> None:
    user = await make_user(db_session)

    assert user.id is not None
    assert user.is_verified is False
    assert user.verified_at is None
    assert user.is_active is True
    assert user.settings == {}
    assert user.created_at is not None
    assert user.updated_at is not None


async def test_find_a_user_by_id(db_session: AsyncSession) -> None:
    user = await make_user(db_session)

    assert await get_user_by_id(db_session, user.id) is user


async def test_find_a_user_by_email_ignores_upper_and_lower_case(
    db_session: AsyncSession,
) -> None:
    user = await make_user(db_session, email="hamza@example.com")

    assert await get_user_by_email(db_session, "Hamza@EXAMPLE.com") is user


async def test_an_unknown_email_finds_nobody(db_session: AsyncSession) -> None:
    assert await get_user_by_email(db_session, "nobody@example.com") is None


async def test_the_same_email_in_other_case_is_rejected(db_session: AsyncSession) -> None:
    await make_user(db_session, email="hamza@example.com")

    # The database itself blocks it (uq_users_email), even if the app forgot to check.
    with pytest.raises(IntegrityError, match="uq_users_email"):
        await make_user(db_session, email="HAMZA@example.com")


async def test_updated_at_changes_on_update(db_session: AsyncSession) -> None:
    user = await make_user(db_session)
    # The whole test is one transaction, where now() never changes. So we first put
    # an old date in updated_at, then check that an update replaces it.
    long_ago = datetime(2000, 1, 1, tzinfo=UTC)
    await db_session.execute(
        text("UPDATE users SET updated_at = :long_ago WHERE id = :id"),
        {"long_ago": long_ago, "id": user.id},
    )
    await db_session.refresh(user)
    assert user.updated_at == long_ago

    user.display_name = "Hamza N."
    await db_session.flush()
    await db_session.refresh(user)

    assert user.updated_at > long_ago
