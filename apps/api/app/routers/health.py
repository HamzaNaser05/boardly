"""Health endpoints (NFR-REL-01).

- /health/live:  "is the app running?"  Always 200 while the process is up.
- /health/ready: "can it do real work?" 200 only if PostgreSQL and Redis both answer.

These return a status report, not an error, so they do not use the error format.
"""

from fastapi import APIRouter, Response, status

from app.services import health as health_service

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
async def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
async def ready(response: Response) -> dict[str, object]:
    database_ok = await health_service.check_database()
    redis_ok = await health_service.check_redis()

    checks = {
        "database": "ok" if database_ok else "error",
        "redis": "ok" if redis_ok else "error",
    }
    all_ok = database_ok and redis_ok
    if not all_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return {"status": "ok" if all_ok else "error", "checks": checks}
