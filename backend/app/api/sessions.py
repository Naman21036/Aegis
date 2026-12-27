"""Tenant- and user-isolated session management endpoints (Phases 1 & 3)."""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_app_settings,
    get_db_session,
    get_session_privacy_manager,
    require_scope,
)
from app.core.config import Settings
from app.core.exceptions import AppError
from app.schemas.session import (
    SessionCloseResponse,
    SessionCreateRequest,
    SessionEntityResponse,
    SessionResponse,
    SessionTokenizeRequest,
    SessionTokenizeResponse,
    TokenReplacementSummary,
)
from app.services.auth_service import AuthenticatedTenant
from app.services.session_service import close_session, create_session, get_owned_session
from app.session.manager import SessionPrivacyManager
from app.vault.key_manager import KeyConfigurationError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.post(
    "",
    response_model=SessionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_session_endpoint(
    payload: SessionCreateRequest,
    tenant: AuthenticatedTenant = Depends(require_scope("sessions:write")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
) -> SessionResponse:
    ttl = (
        payload.ttl_seconds
        if payload.ttl_seconds is not None
        else settings.default_session_ttl_seconds
    )
    if ttl > settings.max_session_ttl_seconds:
        raise AppError(
            code="invalid_ttl",
            message="Requested session TTL exceeds maximum allowed duration.",
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    session_obj, user = await create_session(
        db,
        tenant_id=tenant.tenant_id,
        external_user_ref=payload.user_id,
        ttl_seconds=ttl,
        external_session_ref=payload.external_session_ref,
    )
    return SessionResponse(
        session_id=session_obj.id,
        user_id=user.external_user_ref,
        external_session_ref=session_obj.external_session_ref,
        status=session_obj.status,
        expires_at=session_obj.expires_at,
        closed_at=session_obj.closed_at,
        created_at=session_obj.created_at,
    )


@router.get(
    "/{session_id}",
    response_model=SessionResponse,
)
async def get_session_endpoint(
    session_id: uuid.UUID,
    user_id: str | None = Query(default=None, min_length=1, max_length=255),
    tenant: AuthenticatedTenant = Depends(require_scope("sessions:read")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> SessionResponse:
    session_obj, user = await get_owned_session(
        db,
        tenant_id=tenant.tenant_id,
        session_id=session_id,
        external_user_ref=user_id,
        require_active=False,
    )
    return SessionResponse(
        session_id=session_obj.id,
        user_id=user.external_user_ref,
        external_session_ref=session_obj.external_session_ref,
        status=session_obj.status,
        expires_at=session_obj.expires_at,
        closed_at=session_obj.closed_at,
        created_at=session_obj.created_at,
    )


@router.delete(
    "/{session_id}",
    response_model=SessionCloseResponse,
)
async def close_session_endpoint(
    session_id: uuid.UUID,
    user_id: str | None = Query(default=None, min_length=1, max_length=255),
    tenant: AuthenticatedTenant = Depends(require_scope("sessions:delete")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> SessionCloseResponse:
    session_obj = await close_session(
        db,
        tenant_id=tenant.tenant_id,
        session_id=session_id,
        external_user_ref=user_id,
    )
    return SessionCloseResponse(
        session_id=session_obj.id,
        status=session_obj.status,
        closed_at=session_obj.closed_at,
    )


@router.get(
    "/{session_id}/entities",
    response_model=list[SessionEntityResponse],
)
async def list_session_entities_endpoint(
    session_id: uuid.UUID,
    user_id: str | None = Query(default=None, min_length=1, max_length=255),
    tenant: AuthenticatedTenant = Depends(require_scope("sessions:read")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    manager: SessionPrivacyManager = Depends(get_session_privacy_manager),  # noqa: B008
) -> list[SessionEntityResponse]:
    """List pseudonymous entity metadata for an owned session (never plaintext)."""
    entities = await manager.list_session_entities(
        db,
        tenant_id=tenant.tenant_id,
        session_id=session_id,
        external_user_ref=user_id,
    )
    return [
        SessionEntityResponse(
            token=ent.token,
            entity_type=ent.entity_type,
            confidence=ent.confidence,
            occurrence_count=ent.occurrence_count,
            first_seen_at=ent.first_seen_at,
            last_seen_at=ent.last_seen_at,
        )
        for ent in entities
    ]


@router.post(
    "/{session_id}/tokenize",
    response_model=SessionTokenizeResponse,
)
async def tokenize_in_session_endpoint(
    session_id: uuid.UUID,
    payload: SessionTokenizeRequest,
    tenant: AuthenticatedTenant = Depends(require_scope("sessions:write")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    manager: SessionPrivacyManager = Depends(get_session_privacy_manager),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
) -> SessionTokenizeResponse:
    """Detect and replace PII with consistent session-scoped pseudonymous tokens."""
    if len(payload.text) > settings.max_detect_text_chars:
        raise AppError(
            code="text_too_large",
            message="Input text exceeds maximum allowed length for tokenization.",
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
        )

    try:
        result = await manager.tokenize_text(
            db,
            tenant_id=tenant.tenant_id,
            session_id=session_id,
            text=payload.text,
            external_user_ref=payload.user_id,
            language=payload.language,
        )
    except KeyConfigurationError as exc:
        raise AppError(
            code="vault_unavailable",
            message="Token vault cryptography is not configured.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        ) from exc

    logger.info(
        "Session tokenization completed",
        extra={
            "extra_fields": {
                "tenant_id": str(tenant.tenant_id),
                "session_id": str(session_id),
                "replacement_count": len(result.replacements),
                "degraded": result.degraded,
            }
        },
    )

    return SessionTokenizeResponse(
        session_id=session_id,
        sanitized_text=result.sanitized_text,
        replacements=[
            TokenReplacementSummary(
                entity_type=item.entity_type,
                token=item.token,
                reused=item.reused,
            )
            for item in result.replacements
        ],
        degraded=result.degraded,
    )
