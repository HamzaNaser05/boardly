"""Checks used by the readiness endpoint: can we reach PostgreSQL and Redis?"""

import asyncio

from sqlalchemy import text

from app.core.database import get_engine
from app.core.redis import get_redis

# Give up after this many seconds, so a stuck service cannot hang the health check.
TIMEOUT_SECONDS = 2.0


async def check_database() -> bool:
    """Return True if PostgreSQL answers a simple query."""
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            async with get_engine().connect() as connection:
                await connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


async def check_redis() -> bool:
    """Return True if Redis answers PING."""
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            await get_redis().ping()
        return True
    except Exception:
        return False
