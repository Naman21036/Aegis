"""Explicit state machine and immutable transition logger for erasure requests."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError
from app.models.erasure import ErasureRequest, ErasureStateTransition, ErasureStatus

ALLOWED_TRANSITIONS: dict[ErasureStatus, frozenset[ErasureStatus]] = {
    ErasureStatus.REQUESTED: frozenset({ErasureStatus.VALIDATING, ErasureStatus.REJECTED}),
    ErasureStatus.VALIDATING: frozenset(
        {
            ErasureStatus.REJECTED,
            ErasureStatus.BLOCKED_BY_RETENTION,
            ErasureStatus.MANIFEST_GENERATED,
            ErasureStatus.FAILED,
        }
    ),
    ErasureStatus.BLOCKED_BY_RETENTION: frozenset(
        {ErasureStatus.VALIDATING, ErasureStatus.REJECTED}
    ),
    ErasureStatus.MANIFEST_GENERATED: frozenset(
        {ErasureStatus.QUEUED, ErasureStatus.IN_PROGRESS, ErasureStatus.FAILED}
    ),
    ErasureStatus.QUEUED: frozenset({ErasureStatus.IN_PROGRESS, ErasureStatus.FAILED}),
    ErasureStatus.IN_PROGRESS: frozenset(
        {
            ErasureStatus.VERIFYING,
            ErasureStatus.PARTIALLY_COMPLETED,
            ErasureStatus.FAILED,
        }
    ),
    ErasureStatus.VERIFYING: frozenset(
        {
            ErasureStatus.COMPLETED,
            ErasureStatus.PARTIALLY_COMPLETED,
            ErasureStatus.FAILED,
        }
    ),
    ErasureStatus.PARTIALLY_COMPLETED: frozenset(
        {ErasureStatus.QUEUED, ErasureStatus.IN_PROGRESS, ErasureStatus.VERIFYING}
    ),
    ErasureStatus.FAILED: frozenset(
        {ErasureStatus.QUEUED, ErasureStatus.IN_PROGRESS, ErasureStatus.REJECTED}
    ),
    ErasureStatus.REJECTED: frozenset(),
    ErasureStatus.COMPLETED: frozenset(),
}


async def transition_request_status(
    db: AsyncSession,
    request_obj: ErasureRequest,
    to_status: ErasureStatus,
    *,
    actor: str,
    reason: str | None = None,
) -> ErasureRequest:
    """Validate and persist a state transition on an ErasureRequest."""
    current = ErasureStatus(request_obj.status)
    if current == to_status:
        return request_obj

    allowed = ALLOWED_TRANSITIONS.get(current, frozenset())
    if to_status not in allowed:
        raise ConflictError(f"Invalid erasure transition: {current.value} -> {to_status.value}.")

    now = datetime.now(UTC)
    db.add(
        ErasureStateTransition(
            tenant_id=request_obj.tenant_id,
            erasure_request_id=request_obj.id,
            from_status=current.value,
            to_status=to_status.value,
            actor=actor,
            reason=reason,
        )
    )
    request_obj.status = to_status.value
    request_obj.version += 1
    request_obj.updated_at = now
    if to_status == ErasureStatus.COMPLETED:
        request_obj.completed_at = now
    await db.flush()
    return request_obj
