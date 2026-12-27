"""Health check endpoint distinguishing application, DB, and Redis availability."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import get_app_settings, get_db_manager, get_redis_manager
from app.core.config import Settings
from app.db.redis import RedisManager
from app.db.session import DatabaseManager
from app.schemas.health import DependencyHealth, HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check(
    response: Response,
    settings: Settings = Depends(get_app_settings),  # noqa: B008
    db_manager: DatabaseManager = Depends(get_db_manager),  # noqa: B008
    redis_manager: RedisManager = Depends(get_redis_manager),  # noqa: B008
) -> HealthResponse:
    db_ok = await db_manager.check_health()
    redis_ok = await redis_manager.check_health()

    overall_ok = db_ok and redis_ok
    if not overall_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status="ok" if overall_ok else "degraded",
        service=settings.app_name,
        application="ok",
        dependencies=DependencyHealth(
            database="ok" if db_ok else "unavailable",
            redis="ok" if redis_ok else "unavailable",
        ),
    )
