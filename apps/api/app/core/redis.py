"""Connection to Redis."""

from functools import lru_cache
from typing import Annotated

from fastapi import Depends
from redis.asyncio import Redis

from app.core.config import get_settings

# Every open board keeps one connection busy (app/services/live.py). The library's own limit is
# 100: with 100 viewers, normal requests could not reach Redis any more. Redis itself allows
# 10,000 by default.
MAX_CONNECTIONS = 2000


@lru_cache
def get_redis() -> Redis:
    """Create the Redis client once, on first use."""
    return Redis.from_url(get_settings().redis_url, max_connections=MAX_CONNECTIONS)


# Use this as a parameter type in a router: `redis: RedisDep`.
RedisDep = Annotated[Redis, Depends(get_redis)]
