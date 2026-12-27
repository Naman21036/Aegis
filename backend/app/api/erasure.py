"""Tenant-scoped distributed erasure API endpoints (Phase 6)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db_session, require_scope
from app.core.exceptions import NotFoundError
from app.erasure.orchestrator import ErasureOrchestrator
from app.models.erasure import (
    ErasureManifestEntry,
    ErasureRequest,
    ErasureScope,
    ErasureTask,
    ErasureVerification,
)
from app.services.auth_service import AuthenticatedTenant

router = APIRouter(prefix="/erasure", tags=["erasure"])


class ErasureCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject_ref: str = Field(..., min_length=1, max_length=255)
    scope_type: ErasureScope = ErasureScope.SESSION
    session_id: uuid.UUID | None = None
    reason_category: str = Field(default="user_request", min_length=1, max_length=128)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=200)
    execute_synchronously: bool = False


class ErasureRequestResponse(BaseModel):
    id: uuid.UUID
    scope_type: str
    subject_ref: str
    target_session_id: uuid.UUID | None = None
    reason_category: str
    status: str
    verification_status: str
    retention_status: str
    version: int
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None
    third_party_notice: str = (
        "Erasure applies only to integrated self-hosted backends (PostgreSQL, Token Vault, Redis). "
        "It does not guarantee deletion from external LLM provider logs or offline backups."
    )


class ManifestEntryResponse(BaseModel):
    id: uuid.UUID
    backend: str
    record_category: str
    opaque_record_ref: str
    session_ref: str | None = None
    deletion_strategy: str
    verification_strategy: str
    status: str


class TaskResponse(BaseModel):
    id: uuid.UUID
    backend: str
    status: str
    attempt_count: int
    max_attempts: int
    deleted_count: int
    last_error_code: str | None = None
    next_retry_at: datetime | None = None
    completed_at: datetime | None = None


class VerificationResponse(BaseModel):
    backend: str
    status: str
    verification_method: str
    safe_metadata: dict[str, Any]
    failure_category: str | None = None
    verified_at: datetime


class ErasureDetailResponse(ErasureRequestResponse):
    verifications: list[VerificationResponse] = Field(default_factory=list)


def _serialize_request(req: ErasureRequest) -> ErasureRequestResponse:
    return ErasureRequestResponse(
        id=req.id,
        scope_type=req.scope_type,
        subject_ref=req.subject_ref,
        target_session_id=req.target_session_id,
        reason_category=req.reason_category,
        status=req.status,
        verification_status=req.verification_status,
        retention_status=req.retention_status,
        version=req.version,
        created_at=req.created_at,
        updated_at=req.updated_at,
        completed_at=req.completed_at,
    )


def _get_orchestrator(request: Request) -> ErasureOrchestrator:
    return request.app.state.erasure_orchestrator


@router.post("", response_model=ErasureRequestResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_erasure_request_endpoint(
    payload: ErasureCreateRequest,
    request: Request,
    tenant: AuthenticatedTenant = Depends(require_scope("erasure:write")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> ErasureRequestResponse:
    orchestrator = _get_orchestrator(request)
    actor = f"api_key:{tenant.api_key_id}"
    req, _ = await orchestrator.submit_request(
        db,
        tenant_id=tenant.tenant_id,
        requesting_actor=actor,
        subject_ref=payload.subject_ref,
        scope_type=payload.scope_type.value,
        target_session_id=payload.session_id,
        reason_category=payload.reason_category,
        idempotency_key=payload.idempotency_key,
    )
    if payload.execute_synchronously and req.status == "QUEUED":
        req = await orchestrator.execute_request(
            db, tenant_id=tenant.tenant_id, request_id=req.id, actor=actor
        )
    return _serialize_request(req)


@router.get("", response_model=list[ErasureRequestResponse])
async def list_erasure_requests_endpoint(
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    tenant: AuthenticatedTenant = Depends(require_scope("erasure:read")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> list[ErasureRequestResponse]:
    stmt = select(ErasureRequest).where(ErasureRequest.tenant_id == tenant.tenant_id)
    if status_filter is not None:
        stmt = stmt.where(ErasureRequest.status == status_filter)
    stmt = stmt.order_by(ErasureRequest.created_at.desc()).offset(offset).limit(limit)
    rows = list((await db.execute(stmt)).scalars().all())
    return [_serialize_request(r) for r in rows]


@router.get("/{request_id}", response_model=ErasureDetailResponse)
async def get_erasure_request_endpoint(
    request_id: uuid.UUID,
    tenant: AuthenticatedTenant = Depends(require_scope("erasure:read")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> ErasureDetailResponse:
    req = (
        await db.execute(
            select(ErasureRequest).where(
                ErasureRequest.tenant_id == tenant.tenant_id,
                ErasureRequest.id == request_id,
            )
        )
    ).scalar_one_or_none()
    if req is None:
        raise NotFoundError("Erasure request not found.")
    verifications = list(
        (
            await db.execute(
                select(ErasureVerification).where(
                    ErasureVerification.tenant_id == tenant.tenant_id,
                    ErasureVerification.erasure_request_id == req.id,
                )
            )
        )
        .scalars()
        .all()
    )
    base = _serialize_request(req)
    return ErasureDetailResponse(
        **base.model_dump(),
        verifications=[
            VerificationResponse(
                backend=v.backend,
                status=v.status,
                verification_method=v.verification_method,
                safe_metadata=v.safe_metadata,
                failure_category=v.failure_category,
                verified_at=v.verified_at,
            )
            for v in verifications
        ],
    )


@router.get("/{request_id}/manifest", response_model=list[ManifestEntryResponse])
async def get_erasure_manifest_endpoint(
    request_id: uuid.UUID,
    tenant: AuthenticatedTenant = Depends(require_scope("erasure:read")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> list[ManifestEntryResponse]:
    rows = list(
        (
            await db.execute(
                select(ErasureManifestEntry).where(
                    ErasureManifestEntry.tenant_id == tenant.tenant_id,
                    ErasureManifestEntry.erasure_request_id == request_id,
                )
            )
        )
        .scalars()
        .all()
    )
    return [
        ManifestEntryResponse(
            id=m.id,
            backend=m.backend,
            record_category=m.record_category,
            opaque_record_ref=m.opaque_record_ref,
            session_ref=m.session_ref,
            deletion_strategy=m.deletion_strategy,
            verification_strategy=m.verification_strategy,
            status=m.status,
        )
        for m in rows
    ]


@router.get("/{request_id}/tasks", response_model=list[TaskResponse])
async def get_erasure_tasks_endpoint(
    request_id: uuid.UUID,
    tenant: AuthenticatedTenant = Depends(require_scope("erasure:read")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> list[TaskResponse]:
    rows = list(
        (
            await db.execute(
                select(ErasureTask).where(
                    ErasureTask.tenant_id == tenant.tenant_id,
                    ErasureTask.erasure_request_id == request_id,
                )
            )
        )
        .scalars()
        .all()
    )
    return [
        TaskResponse(
            id=t.id,
            backend=t.backend,
            status=t.status,
            attempt_count=t.attempt_count,
            max_attempts=t.max_attempts,
            deleted_count=t.deleted_count,
            last_error_code=t.last_error_code,
            next_retry_at=t.next_retry_at,
            completed_at=t.completed_at,
        )
        for t in rows
    ]


@router.post("/{request_id}/retry", response_model=ErasureRequestResponse)
async def retry_erasure_request_endpoint(
    request_id: uuid.UUID,
    request: Request,
    tenant: AuthenticatedTenant = Depends(require_scope("erasure:write")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> ErasureRequestResponse:
    orchestrator = _get_orchestrator(request)
    req = await orchestrator.retry_request(
        db,
        tenant_id=tenant.tenant_id,
        request_id=request_id,
        actor=f"api_key:{tenant.api_key_id}",
    )
    return _serialize_request(req)
