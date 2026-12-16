"""Connection to PostgreSQL through SQLAlchemy (async)."""

from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.core.config import get_settings


@lru_cache
def get_engine() -> AsyncEngine:
    """Create the database engine (a pool of connections) once, on first use."""
    return create_async_engine(get_settings().database_url, pool_pre_ping=True)
