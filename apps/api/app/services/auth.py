"""Business rules for accounts: sign-up now; log-in, refresh and log-out later."""

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import EmailTakenError
from app.core.security import hash_password
from app.models.user import User
from app.repositories.users import create_user, get_user_by_email
from app.schemas.user import UserCreate

# The name of the unique rule on users.email (from the naming rules in models/base.py).
EMAIL_UNIQUE_CONSTRAINT = "uq_users_email"


async def sign_up(session: AsyncSession, data: UserCreate) -> User:
    """Create a new, unverified account (FR-AUTH-01, FR-AUTH-07)."""
    # Upper/lower case does not matter: the email column is citext (FR-AUTH-02).
    if await get_user_by_email(session, data.email) is not None:
        raise EmailTakenError("An account with this email already exists.")

    password_hash = await hash_password(data.password)
    try:
        user = await create_user(
            session, email=data.email, password_hash=password_hash, display_name=data.display_name
        )
        await session.commit()
    except IntegrityError as error:
        # Two sign-ups with the same email at the same moment can both pass the check
        # above. The database's unique rule stops the second one; we give it the same
        # answer as the check would have.
        await session.rollback()
        if EMAIL_UNIQUE_CONSTRAINT in str(error.orig):
            raise EmailTakenError("An account with this email already exists.") from None
        raise
    return user
