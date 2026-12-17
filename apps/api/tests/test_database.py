"""Tests for the test setup itself: the real test database and the rollback per test."""

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_engine, get_session
from tests.alembic_runner import run_alembic

pytestmark = pytest.mark.anyio


async def test_tests_use_the_test_database(db_session: AsyncSession) -> None:
    name = await db_session.scalar(text("SELECT current_database()"))

    assert name == "boardly_test"


# The same test runs twice. If the first run's table were still there,
# CREATE TABLE would fail in the second run.
@pytest.mark.parametrize("run", ["first run", "second run"])
async def test_a_commit_in_a_test_is_not_really_saved(db_session: AsyncSession, run: str) -> None:
    # Code under test may call commit(). Inside a test that only ends a savepoint,
    # so the outer transaction (rolled back after the test) still holds everything.
    await db_session.execute(text("CREATE TABLE rollback_check (id integer)"))
    await db_session.execute(text("INSERT INTO rollback_check VALUES (1)"))
    await db_session.commit()

    # Our own session still sees the table...
    assert await db_session.scalar(text("SELECT count(*) FROM rollback_check")) == 1

    # ...but a separate connection does not: nothing was saved for real.
    async with get_engine().connect() as other_connection:
        table = await other_connection.scalar(text("SELECT to_regclass('rollback_check')"))
    assert table is None


async def test_get_session_gives_a_working_session(db_session: AsyncSession) -> None:
    # db_session is here only to make sure the test database exists.
    async for session in get_session():
        assert await session.scalar(text("SELECT 1 + 1")) == 2


async def test_the_models_match_the_migrations(test_database: None) -> None:
    # `alembic check` fails if a model changed but no migration was written for it.
    result = run_alembic("check")

    assert result.returncode == 0, result.stdout + result.stderr
