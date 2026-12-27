"""Provider governance and controlled opt-in live verification APIs (Phase 5)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_app_settings, get_db_session, require_scope
from app.core.config import Settings
from app.models.provider_governance import RetentionStatus
from app.services.auth_service import AuthenticatedTenant
from app.services.provider_governance import (
    EXTERNAL_PROVIDER_WARNING,
    get_or_create_provider_config,
    update_provider_config,
    verify_provider_live,
)

router = APIRouter(prefix="/providers", tags=["providers"])


class ProviderGovernanceResponse(BaseModel):
    provider_name: str
    enabled: bool
    approved: bool
    supported_classifications: list[str]
    supports_vision: bool
    retention_status: str
    retention_notes: str | None = None
    external_processing_acknowledged: bool
    config_version: int
    last_verified_at: datetime | None = None
    external_warning: str = EXTERNAL_PROVIDER_WARNING


class ProviderGovernanceUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool | None = None
    approved: bool | None = None
    supported_classifications: list[str] | None = None
    supports_vision: bool | None = None
    retention_status: RetentionStatus | None = None
    retention_notes: str | None = Field(default=None, max_length=2000)
    external_processing_acknowledged: bool | None = None


class ProviderVerificationResponse(BaseModel):
    provider_name: str
    model: str
    status: str
    latency_ms: float | None = None
    error_category: str | None = None
    verified_at: datetime
    retention_disclaimer: str = EXTERNAL_PROVIDER_WARNING


@router.get("/{provider_name}/governance", response_model=ProviderGovernanceResponse)
async def get_provider_governance_endpoint(
    provider_name: str,
    tenant: AuthenticatedTenant = Depends(require_scope("providers:read")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> ProviderGovernanceResponse:
    cfg = await get_or_create_provider_config(
        db, tenant_id=tenant.tenant_id, provider_name=provider_name
    )
    return ProviderGovernanceResponse(
        provider_name=cfg.provider_name,
        enabled=cfg.enabled,
        approved=cfg.approved,
        supported_classifications=cfg.supported_classifications,
        supports_vision=cfg.supports_vision,
        retention_status=cfg.retention_status,
        retention_notes=cfg.retention_notes,
        external_processing_acknowledged=cfg.external_processing_acknowledged,
        config_version=cfg.config_version,
        last_verified_at=cfg.last_verified_at,
    )


@router.patch("/{provider_name}/governance", response_model=ProviderGovernanceResponse)
async def update_provider_governance_endpoint(
    provider_name: str,
    payload: ProviderGovernanceUpdateRequest,
    tenant: AuthenticatedTenant = Depends(require_scope("providers:write")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> ProviderGovernanceResponse:
    cfg = await update_provider_config(
        db,
        tenant_id=tenant.tenant_id,
        provider_name=provider_name,
        actor=f"api_key:{tenant.api_key_id}",
        enabled=payload.enabled,
        approved=payload.approved,
        supported_classifications=payload.supported_classifications,
        supports_vision=payload.supports_vision,
        retention_status=payload.retention_status,
        retention_notes=payload.retention_notes,
        external_processing_acknowledged=payload.external_processing_acknowledged,
    )
    return ProviderGovernanceResponse(
        provider_name=cfg.provider_name,
        enabled=cfg.enabled,
        approved=cfg.approved,
        supported_classifications=cfg.supported_classifications,
        supports_vision=cfg.supports_vision,
        retention_status=cfg.retention_status,
        retention_notes=cfg.retention_notes,
        external_processing_acknowledged=cfg.external_processing_acknowledged,
        config_version=cfg.config_version,
        last_verified_at=cfg.last_verified_at,
    )


@router.post("/{provider_name}/verify", response_model=ProviderVerificationResponse)
async def verify_provider_endpoint(
    provider_name: str,
    request: Request,
    tenant: AuthenticatedTenant = Depends(require_scope("providers:write")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
) -> ProviderVerificationResponse:
    adapter = request.app.state.gateway_orchestrator.provider
    model = settings.default_llm_model
    rec = await verify_provider_live(
        db,
        tenant_id=tenant.tenant_id,
        provider_adapter=adapter,
        model=model,
        verified_by=f"api_key:{tenant.api_key_id}",
    )
    return ProviderVerificationResponse(
        provider_name=rec.provider_name,
        model=rec.model,
        status=rec.status,
        latency_ms=rec.latency_ms,
        error_category=rec.error_category,
        verified_at=rec.verified_at,
    )
