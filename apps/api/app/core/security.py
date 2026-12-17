"""Password hashing with argon2 (NFR-SEC-01).

We never store a password, only its hash: a one-way scramble. At log-in we hash the
typed password the same way and compare. argon2 is slow on purpose, so someone who
steals the hashes cannot try billions of guesses quickly.
"""

import secrets

from anyio import to_thread
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

PASSWORD_MIN_LENGTH = 8
# Hashing is slow on purpose, so a huge "password" could keep the server busy.
PASSWORD_MAX_LENGTH = 128

# argon2id with the library's recommended settings. Each hash gets its own random
# "salt", so two users with the same password still get different hashes.
_hasher = PasswordHasher()

# The hash of a random password nobody knows. At log-in with an unknown email we still
# check the password against it, so the answer takes as long as for a real account.
# Otherwise the faster answer would reveal that the email has no account.
DUMMY_PASSWORD_HASH = _hasher.hash(secrets.token_urlsafe())


async def hash_password(password: str) -> str:
    """Return the argon2 hash of a password.

    Hashing takes tens of milliseconds of pure CPU work. Run directly, it would freeze
    the server for everyone, so it runs in a separate thread.
    """
    return await to_thread.run_sync(_hasher.hash, password)


def _verify(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        # Wrong password, or the stored value is not a valid argon2 hash.
        return False


async def verify_password(password_hash: str, password: str) -> bool:
    """Return True if the password matches the hash. Also runs in a separate thread."""
    return await to_thread.run_sync(_verify, password_hash, password)
