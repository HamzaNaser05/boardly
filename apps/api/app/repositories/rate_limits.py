"""Redis counters for the rate limits (NFR-SEC-04).

Not a table: a counter is a number that Redis deletes by itself when its time is over.

    key   rate_limit:<what is counted>    value  how many attempts so far
"""

from datetime import timedelta

from redis.asyncio import Redis

KEY_PREFIX = "rate_limit:"


async def count_attempt(redis: Redis, key: str, period: timedelta) -> tuple[int, int]:
    """Add one attempt. Returns how many there are now, and in how many seconds they are forgotten.

    The three commands run together (MULTI/EXEC), so a counter can never be left without an end
    time. NX sets the end time only if there is none yet: new attempts do not make the wait longer.
    """
    async with redis.pipeline(transaction=True) as pipeline:
        pipeline.incr(KEY_PREFIX + key)
        pipeline.expire(KEY_PREFIX + key, period, nx=True)
        pipeline.ttl(KEY_PREFIX + key)
        attempts, _, seconds_left = await pipeline.execute()
    return attempts, seconds_left
