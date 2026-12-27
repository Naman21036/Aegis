"""Immutable privacy audit events and per-stage request lineage service (Phase 5)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.audit import AuditEvent, RequestLineageEvent


class LineageTracker:
    """In-memory collector emitting ordered safe request_lineage rows."""

    def __init__(self, tenant_id: uuid.UUID, request_id: str) -> None:
        self.tenant_id = tenant_id
        self.request_id = request_id
        self._stages: list[RequestLineageEvent] = []
        self._order = 0

    def record(
        self,
        stage_name: str,
        *,
        status: str = "completed",
        policy_id: uuid.UUID | None = None,
        policy_version: int | None = None,
        safe_metadata: dict[str, Any] | None = None,
        failure_category: str | None = None,
    ) -> None:
        self._order += 1
        self._stages.append(
            RequestLineageEvent(
                tenant_id=self.tenant_id,
                request_id=self.request_id,
                stage_name=stage_name,
                stage_order=self._order,
                status=status,
                policy_id=policy_id,
                policy_version=policy_version,
                safe_metadata=safe_metadata or {},
                failure_category=failure_category,
            )
        )

    async def flush(self, db: AsyncSession) -> None:
        if not self._stages:
            return
        db.add_all(self._stages)
        await db.commit()
        self._stages.clear()


async def record_audit_event(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    request_id: str,
    operation: str,
    outcome: str,
    execution_status: str = "completed",
    user_ref: str | None = None,
    session_id: uuid.UUID | None = None,
    policy_id: uuid.UUID | None = None,
    policy_version: int | None = None,
    provider: str | None = None,
    model: str | None = None,
    provider_config_version: int | None = None,
    entity_types: list[str] | None = None,
    entity_count: int = 0,
    actions_summary: dict[str, int] | None = None,
    reason_category: str | None = None,
    latency_ms: float | None = None,
) -> AuditEvent:
    """Persist an immutable, metadata-only audit event (never raw PII)."""
    event = AuditEvent(
        tenant_id=tenant_id,
        request_id=request_id,
        user_ref=user_ref,
        session_id=session_id,
        policy_id=policy_id,
        policy_version=policy_version,
        provider=provider,
        model=model,
        provider_config_version=provider_config_version,
        operation=operation,
        entity_types=entity_types or [],
        entity_count=entity_count,
        actions_summary=actions_summary or {},
        outcome=outcome,
        reason_category=reason_category,
        execution_status=execution_status,
        latency_ms=latency_ms,
    )
    db.add(event)
    await db.commit()
    await db.refresh(event)
    return event


async def query_audit_events(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    outcome: str | None = None,
    policy_id: uuid.UUID | None = None,
    request_id: str | None = None,
    action: str | None = None,
    start_time: datetime | None = None,
    end_time: datetime | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[AuditEvent]:
    stmt = select(AuditEvent).where(AuditEvent.tenant_id == tenant_id)
    if outcome is not None:
        stmt = stmt.where(AuditEvent.outcome == outcome)
    if policy_id is not None:
        stmt = stmt.where(AuditEvent.policy_id == policy_id)
    if request_id is not None:
        stmt = stmt.where(AuditEvent.request_id == request_id)
    if start_time is not None:
        stmt = stmt.where(AuditEvent.created_at >= start_time)
    if end_time is not None:
        stmt = stmt.where(AuditEvent.created_at <= end_time)

    stmt = stmt.order_by(AuditEvent.created_at.desc()).offset(offset).limit(min(limit, 200))
    rows = list((await db.execute(stmt)).scalars().all())
    if action is not None:
        action_key = action.upper()
        rows = [r for r in rows if action_key in (r.actions_summary or {})]
    return rows


async def get_audit_event_by_id(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    event_id: uuid.UUID,
) -> AuditEvent:
    row = (
        await db.execute(
            select(AuditEvent).where(
                AuditEvent.tenant_id == tenant_id,
                AuditEvent.id == event_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Audit event not found.")
    return row


async def get_request_lineage(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    request_id: str,
) -> tuple[list[AuditEvent], list[RequestLineageEvent]]:
    events = list(
        (
            await db.execute(
                select(AuditEvent)
                .where(AuditEvent.tenant_id == tenant_id, AuditEvent.request_id == request_id)
                .order_by(AuditEvent.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    stages = list(
        (
            await db.execute(
                select(RequestLineageEvent)
                .where(
                    RequestLineageEvent.tenant_id == tenant_id,
                    RequestLineageEvent.request_id == request_id,
                )
                .order_by(RequestLineageEvent.stage_order.asc())
            )
        )
        .scalars()
        .all()
    )
    if not events and not stages:
        raise NotFoundError("Request trace not found.")
    return events, stages
