"""Shared test setup. pytest loads this file automatically before the tests.

Tests that use the database or Redis need the containers: `docker compose up -d`.

How it works:
- Tests use their own database, `boardly_test`, never your real `boardly` database.
  It is deleted and created again at the start of every run, then our Alembic
  migrations build the tables (so the migrations are tested too).
- Each test runs inside a transaction that is rolled back at the end, so nothing a
  test writes is left for the next test.
- Tests use Redis database 15 (the app uses 0), emptied after each test.
- All tests and fixtures share one event loop. The database and Redis connections
  belong to the loop that opened them, so they cannot move between loops.
"""

import os
import re
from collections.abc import AsyncIterator
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

# Tests must not depend on anyone's .env file. Real environment variables win over
# .env, so we set test values here, before the app is imported.
# The defaults match .env.example and the CI containers. TEST_DATABASE_URL can change them.
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://boardly:boardly@localhost:5432/boardly_test"
)
TEST_REDIS_DB = 15
TEST_REDIS_URL = f"redis://localhost:6379/{TEST_REDIS_DB}"

os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["REDIS_URL"] = TEST_REDIS_URL
# Only for tests. Real keys live in .env and are never committed.
os.environ["JWT_SECRET"] = "test-only-jwt-secret-never-use-for-real"
# Email settings too: a developer may have Gmail in .env, and tests must never use it.
# These are the Mailpit defaults. (Tests do not even connect: they replace the sender.)
os.environ["SMTP_HOST"] = "localhost"
os.environ["SMTP_PORT"] = "1025"
os.environ["SMTP_USER"] = ""
os.environ["SMTP_PASSWORD"] = ""
os.environ["SMTP_USE_TLS"] = "false"
os.environ["MAIL_FROM"] = "boardly@localhost"
os.environ["FRONTEND_URL"] = "http://localhost:5173"

from app.core.database import (  # noqa: E402  (after the env is set)
    get_engine,
    get_session,
    get_session_factory,
)
from app.core.redis import get_redis  # noqa: E402
from app.main import app  # noqa: E402
from app.models.activity_log import ActivityLog  # noqa: E402
from app.models.board import Board  # noqa: E402
from app.models.user import User  # noqa: E402
from app.repositories.users import create_user  # noqa: E402
from app.services.permission_seed import seed_permissions  # noqa: E402
from tests.alembic_runner import run_alembic  # noqa: E402
from tests.helpers import SavedBoard, make_board, make_card, make_list  # noqa: E402

# We delete this database at the start of every run, so its name must end in "_test".
# That way a wrong TEST_DATABASE_URL can never delete a real database.
_TEST_DATABASE_NAME = re.compile(r"[a-z0-9_]+_test")


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    """Run async tests with asyncio. Session scope: one event loop for the whole run."""
    return "asyncio"


async def recreate_test_database() -> None:
    """Delete the test database if it exists, then create it empty."""
    url = make_url(TEST_DATABASE_URL)
    name = url.database
    if name is None or not _TEST_DATABASE_NAME.fullmatch(name):
        raise ValueError(f"The test database name must end in '_test', got {name!r}.")

    # CREATE/DROP DATABASE cannot run inside a transaction, hence AUTOCOMMIT.
    # We connect to the built-in "postgres" database, because we cannot drop the
    # database we are connected to.
    admin_engine = create_async_engine(
        url.set(database="postgres"), isolation_level="AUTOCOMMIT", poolclass=NullPool
    )
    try:
        async with admin_engine.connect() as connection:
            # WITH (FORCE) closes connections left open by an earlier run that crashed.
            await connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
            await connection.execute(text(f'CREATE DATABASE "{name}"'))
    finally:
        await admin_engine.dispose()


def run_migrations() -> None:
    """Build the tables with our Alembic migrations, like `uv run alembic upgrade head`."""
    result = run_alembic("upgrade", "head")
    if result.returncode != 0:
        pytest.exit(f"The migrations failed:\n{result.stderr}", returncode=1)


@pytest.fixture(scope="session")
async def test_database() -> AsyncIterator[None]:
    """Create the test database once per run, and close all connections at the end."""
    try:
        await recreate_test_database()
    except (OSError, SQLAlchemyError) as error:
        pytest.exit(
            f"Cannot reach PostgreSQL for the tests ({error}).\n"
            "Is it running? Start it with: docker compose up -d",
            returncode=1,
        )
    run_migrations()

    # The permissions and built-in groups are saved for real, once, like when the API
    # starts. (Sign-up needs the User group.) Tests that need an empty table delete the
    # rows inside their own transaction, which is rolled back.
    async with get_session_factory()() as session:
        await seed_permissions(session)
        await session.commit()

    yield

    await get_engine().dispose()
    await get_redis().aclose()


@pytest.fixture
async def db_session(test_database: None) -> AsyncIterator[AsyncSession]:
    """A database session whose changes are all rolled back after the test.

    We open a connection and start a transaction. The session works inside it.
    When code calls session.commit(), SQLAlchemy only ends a "savepoint" (a step
    inside our transaction), so nothing is really saved. At the end we roll the
    whole transaction back.
    """
    async with get_engine().connect() as connection:
        transaction = await connection.begin()
        session = AsyncSession(
            bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
        try:
            yield session
        finally:
            await session.close()
            await transaction.rollback()


@pytest.fixture
async def saved_board(test_database: None) -> AsyncIterator[SavedBoard]:
    """A board with one list and three cards, really committed. Deleted after the test.

    For tests that need two real connections at the same time, like two requests on a real
    server. They cannot use db_session, because nothing it writes is visible to others.
    """
    factory = get_session_factory()
    async with factory() as session:
        user = await create_user(
            session, email="saved-board@example.com", password_hash="x", display_name="Saved"
        )
        board = await make_board(session, user)
        list_ = await make_list(session, board)
        cards = [
            await make_card(session, list_, f"Card {number}", Decimal(1000 * number))
            for number in (1, 2, 3)
        ]
        await session.commit()
    try:
        yield SavedBoard(board.id, list_.id, [card.id for card in cards])
    finally:
        async with factory() as session:
            await session.execute(delete(Board).where(Board.id == board.id))
            # The log stays when its board is deleted, so it needs its own delete.
            await session.execute(delete(ActivityLog).where(ActivityLog.board_id == board.id))
            await session.execute(delete(User).where(User.id == user.id))
            await session.commit()


@pytest.fixture
async def clean_redis(test_database: None) -> AsyncIterator[None]:
    """Empty the test Redis database (number 15 only) after the test."""
    yield
    await get_redis().flushdb()


@pytest.fixture
async def client(db_session: AsyncSession, clean_redis: None) -> AsyncIterator[AsyncClient]:
    """A client that calls the real app directly, without a real server.

    The app's database dependency is replaced by db_session, so everything the app
    writes during the test is rolled back too.
    """

    async def use_test_session() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_session] = use_test_session
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
