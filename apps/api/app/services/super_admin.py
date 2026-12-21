"""The first Super Admin (FR-ADM-01).

Nobody becomes a Super Admin by signing up. A person with access to the server runs the
command in scripts/create_super_admin.py, which uses these functions.

Like the seed, these functions do not commit: the caller does.
"""

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.builtin_groups import SUPER_ADMIN_GROUP_KEY, USER_GROUP_KEY
from app.core.errors import EmailTakenError
from app.core.security import hash_password
from app.models.permission_group import PermissionGroup
from app.models.user import User
from app.repositories.permissions import assign_group, get_group_by_key, has_system_group
from app.repositories.users import create_user, get_user_by_email
from app.schemas.user import UserCreate


async def _get_builtin_group(session: AsyncSession, key: str) -> PermissionGroup:
    group = await get_group_by_key(session, key)
    if group is None:
        raise RuntimeError(f"The built-in '{key}' group is missing: run the seed.")
    return group


async def find_account(session: AsyncSession, email: str) -> User | None:
    """The account with this email, or None. Upper/lower case does not matter."""
    return await get_user_by_email(session, email)


async def create_super_admin(session: AsyncSession, data: UserCreate) -> User:
    """Create a new account that is already verified, with the User and Super Admin groups.

    The password follows the same rules as sign-up (UserCreate) and is stored as an argon2 hash.
    """
    if await get_user_by_email(session, data.email) is not None:
        raise EmailTakenError("An account with this email already exists.")

    user_group = await _get_builtin_group(session, USER_GROUP_KEY)
    super_admin_group = await _get_builtin_group(session, SUPER_ADMIN_GROUP_KEY)

    user = await create_user(
        session,
        email=data.email,
        password_hash=await hash_password(data.password),
        display_name=data.display_name,
    )
    # Nobody can click an email link before the first admin exists, so the account starts verified.
    user.is_verified = True
    user.verified_at = datetime.now(UTC)

    await assign_group(session, user_id=user.id, group_id=user_group.id)
    await assign_group(session, user_id=user.id, group_id=super_admin_group.id)
    return user


async def promote_to_super_admin(session: AsyncSession, user: User) -> bool:
    """Give an existing account the Super Admin group. Nothing else about it changes.

    Returns False if the account already was a Super Admin (and does nothing).
    """
    group = await _get_builtin_group(session, SUPER_ADMIN_GROUP_KEY)
    if await has_system_group(session, user_id=user.id, group_id=group.id):
        return False
    await assign_group(session, user_id=user.id, group_id=group.id)
    return True
