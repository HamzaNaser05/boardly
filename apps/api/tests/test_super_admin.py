"""Tests for the command that creates the first Super Admin (FR-ADM-01, FR-ADM-06 groundwork)."""

import subprocess
import sys

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import SUPER_ADMIN_GROUP_KEY, USER_GROUP_KEY
from app.core.errors import EmailTakenError
from app.core.security import verify_password
from app.models.permission_group import PermissionGroup
from app.models.user import User
from app.models.user_group_assignment import UserGroupAssignment
from app.repositories.users import create_user, get_user_by_email
from app.schemas.user import UserCreate
from app.services.super_admin import create_super_admin, promote_to_super_admin
from scripts.create_super_admin import CommandError, ask_new_password, run
from tests.alembic_runner import API_DIR

pytestmark = pytest.mark.anyio

EMAIL = "admin@example.com"
PASSWORD = "a-good-long-password"


def typed_password() -> str:
    """Stands in for the person typing the password."""
    return PASSWORD


def nobody_types() -> str:
    raise AssertionError("The command must not ask for a password here.")


async def group_keys(session: AsyncSession, user: User) -> list[str]:
    """The keys of the groups this user has system-wide, sorted."""
    rows = await session.scalars(
        select(PermissionGroup.key)
        .join(UserGroupAssignment, UserGroupAssignment.group_id == PermissionGroup.id)
        .where(UserGroupAssignment.user_id == user.id, UserGroupAssignment.board_id.is_(None))
    )
    return sorted(rows)


# --- A new account ----------------------------------------------------------------------


async def test_a_new_super_admin_is_verified_and_has_both_groups(db_session: AsyncSession) -> None:
    message = await run(db_session, EMAIL, "Hamza Naser", typed_password)

    user = await get_user_by_email(db_session, EMAIL)
    assert user is not None
    assert "Created" in message
    assert user.display_name == "Hamza Naser"
    assert user.is_verified is True
    assert user.verified_at is not None
    assert user.is_active is True
    assert await group_keys(db_session, user) == [SUPER_ADMIN_GROUP_KEY, USER_GROUP_KEY]


async def test_the_new_account_can_log_in_with_the_password(db_session: AsyncSession) -> None:
    await run(db_session, EMAIL, "Admin", typed_password)

    user = await get_user_by_email(db_session, EMAIL)
    assert user is not None
    # Stored as a hash, never as the password itself (NFR-SEC-01).
    assert user.password_hash.startswith("$argon2id$")
    assert await verify_password(user.password_hash, PASSWORD)


async def test_a_short_password_is_refused_and_nothing_is_created(
    db_session: AsyncSession,
) -> None:
    with pytest.raises(CommandError, match="password"):
        await run(db_session, EMAIL, "Admin", lambda: "short")

    assert await get_user_by_email(db_session, EMAIL) is None


async def test_a_wrong_email_is_refused_before_the_password_is_asked(
    db_session: AsyncSession,
) -> None:
    with pytest.raises(CommandError, match="not a valid email"):
        await run(db_session, "not-an-email", "Admin", nobody_types)


async def test_the_command_works_on_a_database_without_the_groups(
    db_session: AsyncSession,
) -> None:
    # It runs the seed first, so a fresh database needs no extra step.
    await db_session.execute(delete(PermissionGroup))

    await run(db_session, EMAIL, "Admin", typed_password)

    user = await get_user_by_email(db_session, EMAIL)
    assert user is not None
    assert await group_keys(db_session, user) == [SUPER_ADMIN_GROUP_KEY, USER_GROUP_KEY]


# --- An account that already exists -----------------------------------------------------


async def test_an_existing_account_becomes_super_admin_and_keeps_its_password(
    db_session: AsyncSession,
) -> None:
    account = await create_user(
        db_session, email=EMAIL, password_hash="the-old-hash", display_name="Old name"
    )

    message = await run(db_session, EMAIL.upper(), "Ignored", nobody_types)

    await db_session.refresh(account)
    assert "now a Super Admin" in message
    assert SUPER_ADMIN_GROUP_KEY in await group_keys(db_session, account)
    # Nothing else about the account changed, and no password was asked for.
    assert account.password_hash == "the-old-hash"
    assert account.display_name == "Old name"
    assert account.is_verified is False


async def test_running_the_command_again_changes_nothing(db_session: AsyncSession) -> None:
    await run(db_session, EMAIL, "Admin", typed_password)
    user = await get_user_by_email(db_session, EMAIL)
    assert user is not None
    groups_before = await group_keys(db_session, user)

    message = await run(db_session, EMAIL, "Admin", nobody_types)

    assert "already is a Super Admin" in message
    assert await group_keys(db_session, user) == groups_before


# --- The service functions --------------------------------------------------------------


async def test_creating_an_account_with_a_taken_email_is_refused(db_session: AsyncSession) -> None:
    await create_user(db_session, email=EMAIL, password_hash="x", display_name="A")

    with pytest.raises(EmailTakenError):
        await create_super_admin(
            db_session, UserCreate(email=EMAIL, display_name="Admin", password=PASSWORD)
        )


async def test_promoting_says_whether_anything_changed(db_session: AsyncSession) -> None:
    account = await create_user(db_session, email=EMAIL, password_hash="x", display_name="A")

    assert await promote_to_super_admin(db_session, account) is True
    assert await promote_to_super_admin(db_session, account) is False


# --- The terminal part ------------------------------------------------------------------


def test_the_password_must_be_typed_the_same_twice(monkeypatch: pytest.MonkeyPatch) -> None:
    answers = iter(["one-password-here", "another-password"])
    monkeypatch.setattr("scripts.create_super_admin.getpass", lambda prompt: next(answers))

    with pytest.raises(CommandError, match="not the same"):
        ask_new_password()


def test_the_password_is_returned_when_both_entries_match(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("scripts.create_super_admin.getpass", lambda prompt: PASSWORD)

    assert ask_new_password() == PASSWORD


def test_the_command_has_no_password_option_and_shows_its_help() -> None:
    # The password must never be a command-line argument (it would stay in the shell history).
    result = subprocess.run(
        [sys.executable, "-m", "scripts.create_super_admin", "--help"],
        cwd=API_DIR,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0
    assert "email" in result.stdout
    assert "--name" in result.stdout
    assert "password" not in result.stdout.lower()


def test_the_command_stops_with_a_message_on_a_wrong_email() -> None:
    # A wrong email is found before the database is used, so this changes nothing.
    result = subprocess.run(
        [sys.executable, "-m", "scripts.create_super_admin", "not-an-email"],
        cwd=API_DIR,
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0
    assert "not a valid email" in result.stderr
