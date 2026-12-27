"""Tenant-scoped versioned privacy policy management APIs (Phase 5)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db_session, require_scope
from app.core.exceptions import AppError
from app.models.policy import PolicyAction, PolicyStatus
from app.services.auth_service import AuthenticatedTenant
from app.services.policy_service import (
    create_policy,
    get_policy,
    list_policies,
    list_policy_versions,
    set_policy_status,
    update_policy,
)

router = APIRouter(prefix="/policies", tags=["policies"])


class PolicyRuleSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entity_type: str = Field(default="*", min_length=1, max_length=64)
    action: PolicyAction
    min_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    priority: int = Field(default=0, ge=-1000, le=1000)
    detection_source: str | None = None
    operation: str | None = None
    provider: str | None = None
    model: str | None = None
    destination: str | None = None
    data_classification: str | None = None
    reason: str | None = Field(default=None, max_length=255)


class PolicyCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = None
    default_action: PolicyAction = PolicyAction.TOKENIZE
    rules: list[PolicyRuleSchema] = Field(default_factory=list)


class PolicyUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str | None = None
    default_action: PolicyAction | None = None
    rules: list[PolicyRuleSchema] | None = None


class PolicyVersionResponse(BaseModel):
    id: uuid.UUID
    policy_id: uuid.UUID
    version: int
    default_action: str
    rules: list[dict[str, Any]]
    created_by: str
    created_at: datetime


class PolicyResponse(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None = None
    status: str
    current_version: int
    default_action: str | None = None
    rules: list[dict[str, Any]] | None = None
    created_by: str
    updated_by: str
    created_at: datetime
    updated_at: datetime


@router.get("", response_model=list[PolicyResponse])
async def list_policies_endpoint(
    tenant: AuthenticatedTenant = Depends(require_scope("policies:read")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> list[PolicyResponse]:
    policies = await list_policies(db, tenant_id=tenant.tenant_id)
    return [
        PolicyResponse(
            id=p.id,
            name=p.name,
            description=p.description,
            status=p.status,
            current_version=p.current_version,
            created_by=p.created_by,
            updated_by=p.updated_by,
            created_at=p.created_at,
            updated_at=p.updated_at,
        )
        for p in policies
    ]


@router.post("", response_model=PolicyResponse, status_code=status.HTTP_201_CREATED)
async def create_policy_endpoint(
    payload: PolicyCreateRequest,
    tenant: AuthenticatedTenant = Depends(require_scope("policies:write")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> PolicyResponse:
    actor = f"api_key:{tenant.api_key_id}"
    try:
        policy, ver = await create_policy(
            db,
            tenant_id=tenant.tenant_id,
            name=payload.name,
            description=payload.description,
            default_action=payload.default_action,
            rules=[r.model_dump(exclude_none=True) for r in payload.rules],
            actor=actor,
        )
    except ValueError as exc:
        raise AppError(code="invalid_policy", message=str(exc), status_code=422) from exc

    return PolicyResponse(
        id=policy.id,
        name=policy.name,
        description=policy.description,
        status=policy.status,
        current_version=policy.current_version,
        default_action=ver.default_action,
        rules=ver.rules,
        created_by=policy.created_by,
        updated_by=policy.updated_by,
        created_at=policy.created_at,
        updated_at=policy.updated_at,
    )


@router.get("/{policy_id}", response_model=PolicyResponse)
async def get_policy_endpoint(
    policy_id: uuid.UUID,
    tenant: AuthenticatedTenant = Depends(require_scope("policies:read")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> PolicyResponse:
    policy, ver = await get_policy(db, tenant_id=tenant.tenant_id, policy_id=policy_id)
    return PolicyResponse(
        id=policy.id,
        name=policy.name,
        description=policy.description,
        status=policy.status,
        current_version=policy.current_version,
        default_action=ver.default_action,
        rules=ver.rules,
        created_by=policy.created_by,
        updated_by=policy.updated_by,
        created_at=policy.created_at,
        updated_at=policy.updated_at,
    )


@router.patch("/{policy_id}", response_model=PolicyResponse)
async def update_policy_endpoint(
    policy_id: uuid.UUID,
    payload: PolicyUpdateRequest,
    tenant: AuthenticatedTenant = Depends(require_scope("policies:write")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> PolicyResponse:
    actor = f"api_key:{tenant.api_key_id}"
    rules_raw = (
        [r.model_dump(exclude_none=True) for r in payload.rules]
        if payload.rules is not None
        else None
    )
    policy, ver = await update_policy(
        db,
        tenant_id=tenant.tenant_id,
        policy_id=policy_id,
        description=payload.description,
        default_action=payload.default_action,
        rules=rules_raw,
        actor=actor,
    )
    return PolicyResponse(
        id=policy.id,
        name=policy.name,
        description=policy.description,
        status=policy.status,
        current_version=policy.current_version,
        default_action=ver.default_action,
        rules=ver.rules,
        created_by=policy.created_by,
        updated_by=policy.updated_by,
        created_at=policy.created_at,
        updated_at=policy.updated_at,
    )


@router.get("/{policy_id}/versions", response_model=list[PolicyVersionResponse])
async def list_policy_versions_endpoint(
    policy_id: uuid.UUID,
    tenant: AuthenticatedTenant = Depends(require_scope("policies:read")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> list[PolicyVersionResponse]:
    versions = await list_policy_versions(db, tenant_id=tenant.tenant_id, policy_id=policy_id)
    return [
        PolicyVersionResponse(
            id=v.id,
            policy_id=v.policy_id,
            version=v.version,
            default_action=v.default_action,
            rules=v.rules,
            created_by=v.created_by,
            created_at=v.created_at,
        )
        for v in versions
    ]


@router.post("/{policy_id}/activate", response_model=PolicyResponse)
async def activate_policy_endpoint(
    policy_id: uuid.UUID,
    tenant: AuthenticatedTenant = Depends(require_scope("policies:write")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> PolicyResponse:
    policy = await set_policy_status(
        db,
        tenant_id=tenant.tenant_id,
        policy_id=policy_id,
        target_status=PolicyStatus.ACTIVE,
        actor=f"api_key:{tenant.api_key_id}",
    )
    return PolicyResponse(
        id=policy.id,
        name=policy.name,
        description=policy.description,
        status=policy.status,
        current_version=policy.current_version,
        created_by=policy.created_by,
        updated_by=policy.updated_by,
        created_at=policy.created_at,
        updated_at=policy.updated_at,
    )


@router.post("/{policy_id}/deactivate", response_model=PolicyResponse)
async def deactivate_policy_endpoint(
    policy_id: uuid.UUID,
    tenant: AuthenticatedTenant = Depends(require_scope("policies:write")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> PolicyResponse:
    policy = await set_policy_status(
        db,
        tenant_id=tenant.tenant_id,
        policy_id=policy_id,
        target_status=PolicyStatus.INACTIVE,
        actor=f"api_key:{tenant.api_key_id}",
    )
    return PolicyResponse(
        id=policy.id,
        name=policy.name,
        description=policy.description,
        status=policy.status,
        current_version=policy.current_version,
        created_by=policy.created_by,
        updated_by=policy.updated_by,
        created_at=policy.created_at,
        updated_at=policy.updated_at,
    )
