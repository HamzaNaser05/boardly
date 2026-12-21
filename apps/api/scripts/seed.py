"""Fill the permissions and the built-in groups (safe to run again).

Run it with:  uv run python -m scripts.seed

The API does the same at start-up, so you only need this to run it by hand.
"""

import asyncio

from app.core.database import get_engine, get_session_factory
from app.core.logging_config import setup_logging
from app.core.redis import get_redis
from app.services.permission_seed import seed_and_commit


async def main() -> None:
    async with get_session_factory()() as session:
        await seed_and_commit(session, get_redis())
    await get_engine().dispose()
    await get_redis().aclose()
    print("Permissions and built-in groups are up to date.")


if __name__ == "__main__":
    setup_logging()
    asyncio.run(main())
