"""Rate limits: how often something may be tried (NFR-SEC-04, NFR-SEC-11).

The counters are in Redis, so all API containers count together.
"""

import logging
import math
import uuid
from dataclasses import dataclass
from datetime import timedelta

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.errors import TooManyRequestsError
from app.repositories.rate_limits import count_attempt

logger = logging.getLogger(__name__)

SECONDS_PER_MINUTE = 60


@dataclass(frozen=True)
class RateLimit:
    """At most `max_attempts` in `period`. The period starts with the first attempt."""

    # Part of the Redis key, so every limit has its own counters.
    name: str
    max_attempts: int
    period: timedelta


LOG_IN_LIMIT = RateLimit("log_in", max_attempts=5, period=timedelta(minutes=1))
SIGN_UP_LIMIT = RateLimit("sign_up", max_attempts=5, period=timedelta(minutes=1))
INVITATION_LIMIT = RateLimit("invitation", max_attempts=20, period=timedelta(hours=1))


async def limit_by_ip_and_email(redis: Redis, limit: RateLimit, ip: str, email: str) -> None:
    """Count one log-in or sign-up, or refuse it with a 429.

    By email: many computers cannot guess the password of one account. By IP address: one
    computer cannot try one password on many accounts.

    The IP address comes first. When it is refused, the email is not counted, so a blocked
    computer cannot go on using up the attempts of somebody else's email.
    """
    await _count(redis, limit, f"ip:{ip}")
    # Lower case, like the database: "SARA@example.com" is the same account.
    await _count(redis, limit, f"email:{email.lower()}")


async def limit_by_user(redis: Redis, limit: RateLimit, user_id: uuid.UUID) -> None:
    """Count one action of a logged-in user, or refuse it with a 429."""
    await _count(redis, limit, f"user:{user_id}")


async def _count(redis: Redis, limit: RateLimit, who: str) -> None:
    try:
        attempts, seconds_left = await count_attempt(redis, f"{limit.name}:{who}", limit.period)
    except RedisError:
        # Go on without the limit. Otherwise a problem with Redis would lock everybody out.
        logger.exception("rate limit not checked", extra={"data": {"limit": limit.name}})
        return
    if attempts > limit.max_attempts:
        # Redis rounds, so it can say 0 just before the end.
        wait = max(seconds_left, 1)
        raise TooManyRequestsError(
            f"Too many attempts. Please try again in {_as_text(wait)}.", retry_after_seconds=wait
        )


def _as_text(seconds: int) -> str:
    """ "1 second", "40 seconds" or "35 minutes". Minutes are rounded up: never too early."""
    if seconds <= SECONDS_PER_MINUTE:
        number, unit = seconds, "second"
    else:
        number, unit = math.ceil(seconds / SECONDS_PER_MINUTE), "minute"
    return f"{number} {unit}" if number == 1 else f"{number} {unit}s"
