"""Tenant-scoped immutable audit event and request lineage query APIs (Phase 5)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db_session, require_scope
from app.audit.service import get_audit_event_by_id, get_request_lineage, query_audit_events
from app.services.auth_service import AuthenticatedTenant

router = APIRouter(prefix="/audit", tags=["audit"])


class AuditEventResponse(BaseModel):
    id: uuid.UUID
    request_id: str
    user_ref: str | None = None
    session_id: uuid.UUID | None = None
    policy_id: uuid.UUID | None = None
    policy_version: int | None = None
    provider: str | None = None
    model: str | None = None
    provider_config_version: int | None = None
    operation: str
    entity_types: list[str]
    entity_count: int
    actions_summary: dict[str, int]
    outcome: str
    reason_category: str | None = None
    execution_status: str
    latency_ms: float | None = None
    created_at: datetime


class LineageStageResponse(BaseModel):
    id: uuid.UUID
    stage_name: str
    stage_order: int
    status: str
    policy_id: uuid.UUID | None = None
    policy_version: int | None = None
    safe_metadata: dict[str, Any]
    failure_category: str | None = None
    created_at: datetime


class RequestTraceResponse(BaseModel):
    request_id: str
    audit_events: list[AuditEventResponse]
    lineage_stages: list[LineageStageResponse]


def _serialize_event(ev: Any) -> AuditEventResponse:
    return AuditEventResponse(
        id=ev.id,
        request_id=ev.request_id,
        user_ref=ev.user_ref,
        session_id=ev.session_id,
        policy_id=ev.policy_id,
        policy_version=ev.policy_version,
        provider=ev.provider,
        model=ev.model,
        provider_config_version=ev.provider_config_version,
        operation=ev.operation,
        entity_types=ev.entity_types,
        entity_count=ev.entity_count,
        actions_summary=ev.actions_summary,
        outcome=ev.outcome,
        reason_category=ev.reason_category,
        execution_status=ev.execution_status,
        latency_ms=ev.latency_ms,
        created_at=ev.created_at,
    )


@router.get("/events", response_model=list[AuditEventResponse])
async def list_audit_events_endpoint(
    outcome: str | None = Query(default=None),
    policy_id: uuid.UUID | None = Query(default=None),  # noqa: B008
    request_id: str | None = Query(default=None),
    action: str | None = Query(default=None),
    start_time: datetime | None = Query(default=None),  # noqa: B008
    end_time: datetime | None = Query(default=None),  # noqa: B008
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    tenant: AuthenticatedTenant = Depends(require_scope("audit:read")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> list[AuditEventResponse]:
    events = await query_audit_events(
        db,
        tenant_id=tenant.tenant_id,
        outcome=outcome,
        policy_id=policy_id,
        request_id=request_id,
        action=action,
        start_time=start_time,
        end_time=end_time,
        limit=limit,
        offset=offset,
    )
    return [_serialize_event(ev) for ev in events]


@router.get("/events/{event_id}", response_model=AuditEventResponse)
async def get_audit_event_endpoint(
    event_id: uuid.UUID,
    tenant: AuthenticatedTenant = Depends(require_scope("audit:read")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> AuditEventResponse:
    ev = await get_audit_event_by_id(db, tenant_id=tenant.tenant_id, event_id=event_id)
    return _serialize_event(ev)


@router.get("/requests/{request_id}", response_model=RequestTraceResponse)
async def get_request_lineage_endpoint(
    request_id: str,
    tenant: AuthenticatedTenant = Depends(require_scope("audit:read")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> RequestTraceResponse:
    events, stages = await get_request_lineage(
        db, tenant_id=tenant.tenant_id, request_id=request_id
    )
    return RequestTraceResponse(
        request_id=request_id,
        audit_events=[_serialize_event(ev) for ev in events],
        lineage_stages=[
            LineageStageResponse(
                id=st.id,
                stage_name=st.stage_name,
                stage_order=st.stage_order,
                status=st.status,
                policy_id=st.policy_id,
                policy_version=st.policy_version,
                safe_metadata=st.safe_metadata,
                failure_category=st.failure_category,
                created_at=st.created_at,
            )
            for st in stages
        ],
    )
