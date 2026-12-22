"""Connection to PostgreSQL through SQLAlchemy (async)."""

from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings


@lru_cache
def get_engine() -> AsyncEngine:
    """Create the database engine (a pool of connections) once, on first use."""
    return create_async_engine(get_settings().database_url, pool_pre_ping=True)


@lru_cache
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Create the session factory once. It makes a new session each time it is called.

    expire_on_commit=False: after a commit, objects keep their values, so we can still
    read them (e.g. to build the response) without another database query.
    """
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one database session per request, closed when the request ends.

    Use it in a router with `session: AsyncSession = Depends(get_session)` and pass the
    session down to the services and repositories. Services decide when to commit.
    """
    async with get_session_factory()() as session:
        yield session


# Use this as a parameter type in a router: `session: SessionDep`.
SessionDep = Annotated[AsyncSession, Depends(get_session)]

# For code that lives longer than one request, like a WebSocket. It opens a short session each
# time it needs one, so an open board does not keep a database connection busy for hours:
# `async with session_factory() as session:`.
SessionFactoryDep = Annotated[async_sessionmaker[AsyncSession], Depends(get_session_factory)]
