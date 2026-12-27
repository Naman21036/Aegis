"""Retention period and legal-hold evaluation service (Phase 6)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.models.erasure import LegalHold, RetentionPolicy
from app.models.privacy_session import PrivacySession


@dataclass(frozen=True, slots=True)
class RetentionCheckResult:
    blocked: bool
    reason_category: str | None = None
    hold_id: uuid.UUID | None = None


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


async def evaluate_retention_and_holds(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    subject_ref: str,
    target_session_id: uuid.UUID | None,
    scope_type: str,
) -> RetentionCheckResult:
    """Check active legal holds and tenant retention policy before allowing erasure."""
    holds = list(
        (
            await db.execute(
                select(LegalHold).where(
                    LegalHold.tenant_id == tenant_id,
                    LegalHold.active.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )
    for hold in holds:
        matches_subject = hold.subject_ref is not None and hold.subject_ref == subject_ref
        matches_session = (
            hold.session_id is not None
            and target_session_id is not None
            and hold.session_id == target_session_id
        )
        if matches_subject or matches_session:
            return RetentionCheckResult(
                blocked=True,
                reason_category=f"legal_hold:{hold.reason_category}",
                hold_id=hold.id,
            )

    ret_policy = (
        await db.execute(
            select(RetentionPolicy).where(
                RetentionPolicy.tenant_id == tenant_id,
                RetentionPolicy.scope_type == scope_type,
                RetentionPolicy.active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if ret_policy is not None and ret_policy.min_retention_seconds > 0 and target_session_id:
        sess = (
            await db.execute(
                select(PrivacySession).where(
                    PrivacySession.tenant_id == tenant_id,
                    PrivacySession.id == target_session_id,
                )
            )
        ).scalar_one_or_none()
        if sess is not None:
            age_seconds = (datetime.now(UTC) - _as_utc(sess.created_at)).total_seconds()
            if age_seconds < ret_policy.min_retention_seconds:
                return RetentionCheckResult(
                    blocked=True,
                    reason_category=f"retention_period:{ret_policy.reason_category}",
                )

    return RetentionCheckResult(blocked=False)


async def release_legal_hold(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    hold_id: uuid.UUID,
    actor: str,
) -> LegalHold:
    hold = (
        await db.execute(
            select(LegalHold).where(LegalHold.tenant_id == tenant_id, LegalHold.id == hold_id)
        )
    ).scalar_one_or_none()
    if hold is None:
        raise NotFoundError("Legal hold not found.")
    hold.active = False
    hold.released_by = actor
    hold.released_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(hold)
    return hold
