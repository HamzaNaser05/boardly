"""Connection to Redis."""

from functools import lru_cache

from redis.asyncio import Redis

from app.core.config import get_settings


@lru_cache
def get_redis() -> Redis:
    """Create the Redis client once, on first use."""
    return Redis.from_url(get_settings().redis_url)
