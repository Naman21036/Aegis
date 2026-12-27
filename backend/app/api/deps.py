"""FastAPI dependencies for DB, Redis, settings, and tenant authentication."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.db.redis import RedisManager
from app.db.session import DatabaseManager
from app.detection.engine import DetectionEngine
from app.gateway.orchestrator import AIGatewayOrchestrator
from app.services.auth_service import AuthenticatedTenant, authenticate_api_key
from app.session.manager import SessionPrivacyManager

bearer_scheme = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_db_manager(request: Request) -> DatabaseManager:
    return request.app.state.db


def get_redis_manager(request: Request) -> RedisManager:
    return request.app.state.redis


def get_detection_engine(request: Request) -> DetectionEngine:
    return request.app.state.detection_engine


def get_session_privacy_manager(request: Request) -> SessionPrivacyManager:
    return request.app.state.session_privacy_manager


def get_gateway_orchestrator(request: Request) -> AIGatewayOrchestrator:
    return request.app.state.gateway_orchestrator


async def get_db_session(
    db_manager: DatabaseManager = Depends(get_db_manager),  # noqa: B008
) -> AsyncIterator[AsyncSession]:
    async for session in db_manager.get_session():
        yield session


async def get_current_tenant(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
) -> AuthenticatedTenant:
    """Resolve authenticated tenant solely from the Bearer API credential."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise UnauthorizedError("Missing or malformed authentication credentials.")
    return await authenticate_api_key(
        db,
        raw_key=credentials.credentials,
        secret_key=settings.secret_key,
    )


def require_scope(scope: str) -> Callable[..., AuthenticatedTenant]:
    """Dependency factory enforcing a required API key scope."""

    def _check_scope(
        tenant: AuthenticatedTenant = Depends(get_current_tenant),  # noqa: B008
    ) -> AuthenticatedTenant:
        if not tenant.has_scope(scope):
            raise ForbiddenError("Insufficient permissions for this operation.")
        return tenant

    return _check_scope
