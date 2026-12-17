"""Entry point of the Boardly API.

Run it with:  uv run uvicorn app.main:app --reload
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.database import get_engine
from app.core.redis import get_redis
from app.routers import health


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    # Code before "yield" runs at startup, code after it runs at shutdown.
    yield
    # Close open connections cleanly when the server stops.
    await get_engine().dispose()
    await get_redis().aclose()


app = FastAPI(title="Boardly API", version="0.1.0", lifespan=lifespan)
app.include_router(health.router)
