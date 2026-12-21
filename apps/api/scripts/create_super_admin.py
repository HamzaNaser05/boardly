"""Create the first Super Admin, or give an existing account the Super Admin group.

Run it with:  uv run python -m scripts.create_super_admin you@example.com

- If no account has that email, it asks for a password (typed twice, hidden) and creates
  a verified account.
- If the account exists, it only adds the Super Admin group. Its password is not changed.
- Running it again changes nothing.

The password is asked in the terminal and never taken from the command line, because
the command line is kept in the shell history.
"""

import argparse
import asyncio
from collections.abc import Callable
from getpass import getpass

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_engine, get_session_factory
from app.core.logging_config import setup_logging
from app.core.redis import get_redis
from app.schemas.user import UserCreate
from app.services.permission_seed import seed_permissions
from app.services.permissions import clear_all_permissions
from app.services.super_admin import create_super_admin, find_account, promote_to_super_admin

DEFAULT_DISPLAY_NAME = "Super Admin"


class CommandError(Exception):
    """Something the person running the command can fix. Its message is shown as it is."""


def ask_new_password() -> str:
    """Ask for the password twice, without showing it."""
    password = getpass("Password for the new account: ")
    if getpass("Type it again: ") != password:
        raise CommandError("The two passwords are not the same.")
    return password


async def run(
    session: AsyncSession,
    email: str,
    display_name: str,
    read_password: Callable[[], str],
) -> str:
    """Do the work and return the message to show. The caller commits."""
    # Check the email first, so nobody types a password twice and only then hears it is wrong.
    try:
        TypeAdapter(EmailStr).validate_python(email)
    except ValidationError:
        raise CommandError(f"'{email}' is not a valid email address.") from None

    # Make sure the groups exist, so the command also works on a fresh database.
    await seed_permissions(session)

    account = await find_account(session, email)
    if account is not None:
        if await promote_to_super_admin(session, account):
            return f"{account.email} is now a Super Admin. Their password was not changed."
        return f"{account.email} already is a Super Admin. Nothing changed."

    try:
        data = UserCreate(email=email, display_name=display_name, password=read_password())
    except ValidationError as error:
        problems = "; ".join(f"{detail['loc'][0]}: {detail['msg']}" for detail in error.errors())
        raise CommandError(f"Not saved. {problems}") from None
    user = await create_super_admin(session, data)
    return f"Created the Super Admin account {user.email}. You can log in now."


async def main(email: str, display_name: str) -> None:
    try:
        async with get_session_factory()() as session:
            message = await run(session, email, display_name, ask_new_password)
            await session.commit()
        # The new Super Admin group must work at once, so forget the saved permissions.
        await clear_all_permissions(get_redis())
        print(message)
    finally:
        await get_engine().dispose()
        await get_redis().aclose()


if __name__ == "__main__":
    setup_logging()
    parser = argparse.ArgumentParser(description="Create the first Super Admin.")
    parser.add_argument("email", help="the email of the account")
    parser.add_argument(
        "--name",
        default=DEFAULT_DISPLAY_NAME,
        help=f'display name for a new account (default: "{DEFAULT_DISPLAY_NAME}")',
    )
    arguments = parser.parse_args()
    try:
        asyncio.run(main(arguments.email, arguments.name))
    except CommandError as error:
        raise SystemExit(f"Error: {error}") from None
