"""Redis storage for email verification tokens (ADR 0010).

Not a table: a token lives 24 hours and then disappears by itself. The key is the
SHA-256 hash of the token and the value is the user's ID. If Redis is flushed, pending
links stop working and the user asks for a new one.
"""

import uuid

from redis.asyncio import Redis

from app.core.tokens import VERIFICATION_TOKEN_LIFETIME

TOKEN_KEY_PREFIX = "email_verification:"
COOLDOWN_KEY_PREFIX = "email_verification_cooldown:"


async def store_token(redis: Redis, token_hash: str, user_id: uuid.UUID) -> None:
    """Save a token hash for the user. Redis deletes it after 24 hours."""
    await redis.set(
        TOKEN_KEY_PREFIX + token_hash,
        str(user_id),
        ex=int(VERIFICATION_TOKEN_LIFETIME.total_seconds()),
    )


async def take_token(redis: Redis, token_hash: str) -> uuid.UUID | None:
    """Return the user ID for this token and delete the token, or None if there is none.

    GETDEL reads and deletes in one step. Even if two requests use the link at the same
    moment, only one of them gets the user ID: the link works once.
    """
    value = await redis.getdel(TOKEN_KEY_PREFIX + token_hash)
    if value is None:
        return None
    # Redis gives bytes back (or text, if the client is set to decode).
    return uuid.UUID(value.decode() if isinstance(value, bytes) else value)


async def delete_token(redis: Redis, token_hash: str) -> None:
    await redis.delete(TOKEN_KEY_PREFIX + token_hash)


async def start_cooldown(redis: Redis, user_id: uuid.UUID, seconds: int) -> bool:
    """Block this user from asking again for `seconds`. Returns False if already blocked.

    SET ... NX only sets the key if it does not exist yet, so the check and the block
    happen in one step.
    """
    return bool(await redis.set(COOLDOWN_KEY_PREFIX + str(user_id), 1, nx=True, ex=seconds))


async def clear_cooldown(redis: Redis, user_id: uuid.UUID) -> None:
    await redis.delete(COOLDOWN_KEY_PREFIX + str(user_id))
