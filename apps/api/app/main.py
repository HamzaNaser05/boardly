"""Entry point of the Boardly API.

Run it with:  uv run uvicorn app.main:app --reload
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings
from app.core.database import get_engine, get_session_factory
from app.core.errors import register_error_handlers
from app.core.logging_config import setup_logging
from app.core.middleware import request_context_middleware
from app.core.redis import get_redis
from app.routers import (
    admin_activity,
    admin_boards,
    admin_groups,
    admin_users,
    auth,
    boards,
    cards,
    comments,
    health,
    invitations,
    lists,
    live,
    members,
    users,
)
from app.services.permission_seed import seed_and_commit

setup_logging()

# Every feature endpoint lives under this prefix. Health checks do not (they are for
# Docker and load balancers, not for the frontend).
API_V1_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    # Code before "yield" runs at startup, code after it runs at shutdown.
    # Read the settings now, so a missing or invalid setting (e.g. a JWT_SECRET that
    # is too short) stops the server at startup instead of failing the first request.
    get_settings()
    # Make sure the permissions and built-in groups exist (safe to repeat), so a fresh
    # database works without a manual step.
    async with get_session_factory()() as session:
        await seed_and_commit(session, get_redis())
    yield
    # Close open connections cleanly when the server stops.
    await get_engine().dispose()
    await get_redis().aclose()


app = FastAPI(title="Boardly API", version="1.0.0", lifespan=lifespan)
register_error_handlers(app)
app.add_middleware(BaseHTTPMiddleware, dispatch=request_context_middleware)
app.include_router(health.router)
app.include_router(auth.router, prefix=API_V1_PREFIX)
app.include_router(users.router, prefix=API_V1_PREFIX)
app.include_router(boards.router, prefix=API_V1_PREFIX)
app.include_router(lists.router, prefix=API_V1_PREFIX)
app.include_router(cards.router, prefix=API_V1_PREFIX)
app.include_router(comments.router, prefix=API_V1_PREFIX)
app.include_router(members.router, prefix=API_V1_PREFIX)
app.include_router(invitations.router, prefix=API_V1_PREFIX)
app.include_router(invitations.accept_router, prefix=API_V1_PREFIX)
app.include_router(live.router, prefix=API_V1_PREFIX)
app.include_router(admin_groups.router, prefix=API_V1_PREFIX)
app.include_router(admin_users.router, prefix=API_V1_PREFIX)
app.include_router(admin_boards.router, prefix=API_V1_PREFIX)
app.include_router(admin_activity.router, prefix=API_V1_PREFIX)
