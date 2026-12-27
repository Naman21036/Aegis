"""PostgreSQL erasure adapter for privacy_sessions (preserves immutable audit_events)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.erasure.adapters.base import (
    AdapterDeleteResult,
    AdapterVerifyResult,
    DiscoveredRecord,
)
from app.models.erasure import VerificationStatus
from app.models.privacy_session import PrivacySession, SessionStatus
from app.models.user import User


class PostgresErasureAdapter:
    """Marks owned sessions erased (preserving non-PII audit evidence)."""

    backend_name = "postgresql"

    async def discover(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        subject_ref: str,
        target_session_id: uuid.UUID | None,
    ) -> list[DiscoveredRecord]:
        if target_session_id is not None:
            stmt = select(PrivacySession.id).where(
                PrivacySession.tenant_id == tenant_id,
                PrivacySession.id == target_session_id,
            )
        else:
            stmt = (
                select(PrivacySession.id)
                .join(
                    User,
                    (User.tenant_id == PrivacySession.tenant_id)
                    & (User.id == PrivacySession.user_id),
                )
                .where(
                    PrivacySession.tenant_id == tenant_id,
                    User.external_user_ref == subject_ref,
                )
            )
        session_ids = list((await db.execute(stmt)).scalars().all())
        return [
            DiscoveredRecord(
                backend=self.backend_name,
                record_category="privacy_session",
                opaque_record_ref=f"session:{sid}",
                session_ref=str(sid),
                deletion_strategy="transition_erased_and_clear_external_ref",
                verification_strategy="sql_status_erased_check",
            )
            for sid in session_ids
        ]

    async def delete(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        target_refs: list[str],
    ) -> AdapterDeleteResult:
        sids = [uuid.UUID(r.split(":", 1)[1]) for r in target_refs if r.startswith("session:")]
        if not sids:
            return AdapterDeleteResult(success=True, deleted_count=0)
        try:
            now = datetime.now(UTC)
            res = await db.execute(
                update(PrivacySession)
                .where(
                    PrivacySession.tenant_id == tenant_id,
                    PrivacySession.id.in_(sids),
                )
                .values(
                    status=SessionStatus.ERASED.value,
                    external_session_ref=None,
                    closed_at=now,
                    updated_at=now,
                )
            )
            await db.flush()
            return AdapterDeleteResult(success=True, deleted_count=int(res.rowcount or 0))  # type: ignore[attr-defined]
        except Exception:
            await db.rollback()
            return AdapterDeleteResult(
                success=False, error_code="postgres_delete_error", retryable=True
            )

    async def verify(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        target_refs: list[str],
    ) -> AdapterVerifyResult:
        sids = [uuid.UUID(r.split(":", 1)[1]) for r in target_refs if r.startswith("session:")]
        if not sids:
            return AdapterVerifyResult(
                status=VerificationStatus.NOT_FOUND,
                verification_method="sql_status_erased_check",
                safe_metadata={"checked_refs": 0},
            )
        remaining = int(
            (
                await db.execute(
                    select(func.count(PrivacySession.id)).where(
                        PrivacySession.tenant_id == tenant_id,
                        PrivacySession.id.in_(sids),
                        PrivacySession.status != SessionStatus.ERASED.value,
                    )
                )
            ).scalar_one()
            or 0
        )
        if remaining == 0:
            return AdapterVerifyResult(
                status=VerificationStatus.DELETED_AND_VERIFIED,
                verification_method="sql_status_erased_check",
                safe_metadata={"checked_refs": len(sids), "remaining_active": 0},
            )
        return AdapterVerifyResult(
            status=VerificationStatus.VERIFICATION_FAILED,
            verification_method="sql_status_erased_check",
            safe_metadata={"checked_refs": len(sids), "remaining_active": remaining},
            failure_category="sessions_not_erased",
        )
