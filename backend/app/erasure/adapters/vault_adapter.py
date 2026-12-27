"""TokenVault & SessionEntity erasure adapter (PostgreSQL-backed)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.erasure.adapters.base import (
    AdapterDeleteResult,
    AdapterVerifyResult,
    DiscoveredRecord,
)
from app.models.erasure import VerificationStatus
from app.models.privacy_session import PrivacySession
from app.models.session_entity import SessionEntity
from app.models.token_vault import TokenVaultEntry, VaultEntryStatus
from app.models.user import User


class TokenVaultErasureAdapter:
    """Deletes encrypted vault mappings, nonces, fingerprints, and registry records."""

    backend_name = "token_vault"

    async def _resolve_session_ids(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        subject_ref: str,
        target_session_id: uuid.UUID | None,
    ) -> list[uuid.UUID]:
        if target_session_id is not None:
            row = (
                await db.execute(
                    select(PrivacySession.id).where(
                        PrivacySession.tenant_id == tenant_id,
                        PrivacySession.id == target_session_id,
                    )
                )
            ).scalar_one_or_none()
            return [row] if row is not None else []

        stmt = (
            select(PrivacySession.id)
            .join(
                User,
                (User.tenant_id == PrivacySession.tenant_id) & (User.id == PrivacySession.user_id),
            )
            .where(
                PrivacySession.tenant_id == tenant_id,
                User.external_user_ref == subject_ref,
            )
        )
        return list((await db.execute(stmt)).scalars().all())

    async def discover(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        subject_ref: str,
        target_session_id: uuid.UUID | None,
    ) -> list[DiscoveredRecord]:
        session_ids = await self._resolve_session_ids(
            db,
            tenant_id=tenant_id,
            subject_ref=subject_ref,
            target_session_id=target_session_id,
        )
        if not session_ids:
            return []

        vault_rows = list(
            (
                await db.execute(
                    select(TokenVaultEntry.id, TokenVaultEntry.session_id).where(
                        TokenVaultEntry.tenant_id == tenant_id,
                        TokenVaultEntry.session_id.in_(session_ids),
                    )
                )
            ).all()
        )
        entity_rows = list(
            (
                await db.execute(
                    select(SessionEntity.id, SessionEntity.session_id).where(
                        SessionEntity.tenant_id == tenant_id,
                        SessionEntity.session_id.in_(session_ids),
                    )
                )
            ).all()
        )

        discovered: list[DiscoveredRecord] = []
        for vid, sid in vault_rows:
            discovered.append(
                DiscoveredRecord(
                    backend=self.backend_name,
                    record_category="token_vault_entry",
                    opaque_record_ref=f"vault:{vid}",
                    session_ref=str(sid),
                    deletion_strategy="hard_delete_row_and_ciphertext",
                    verification_strategy="sql_count_zero",
                )
            )
        for eid, sid in entity_rows:
            discovered.append(
                DiscoveredRecord(
                    backend=self.backend_name,
                    record_category="session_entity_mapping",
                    opaque_record_ref=f"entity:{eid}",
                    session_ref=str(sid),
                    deletion_strategy="hard_delete_registry_and_fingerprint",
                    verification_strategy="sql_count_zero",
                )
            )
        return discovered

    async def delete(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        target_refs: list[str],
    ) -> AdapterDeleteResult:
        vault_ids = [
            uuid.UUID(r.split(":", 1)[1]) for r in target_refs if r.startswith("vault:")
        ]
        entity_ids = [
            uuid.UUID(r.split(":", 1)[1]) for r in target_refs if r.startswith("entity:")
        ]
        deleted_total = 0
        try:
            if vault_ids:
                res_v = await db.execute(
                    delete(TokenVaultEntry).where(
                        TokenVaultEntry.tenant_id == tenant_id,
                        TokenVaultEntry.id.in_(vault_ids),
                    )
                )
                deleted_total += int(res_v.rowcount or 0)  # type: ignore[attr-defined]
            if entity_ids:
                res_e = await db.execute(
                    delete(SessionEntity).where(
                        SessionEntity.tenant_id == tenant_id,
                        SessionEntity.id.in_(entity_ids),
                    )
                )
                deleted_total += int(res_e.rowcount or 0)  # type: ignore[attr-defined]
            await db.flush()
            return AdapterDeleteResult(success=True, deleted_count=deleted_total)
        except Exception:
            await db.rollback()
            return AdapterDeleteResult(
                success=False, error_code="vault_delete_error", retryable=True
            )

    async def verify(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        target_refs: list[str],
    ) -> AdapterVerifyResult:
        if not target_refs:
            return AdapterVerifyResult(
                status=VerificationStatus.NOT_FOUND,
                verification_method="sql_count_zero",
                safe_metadata={"checked_refs": 0},
            )
        vault_ids = [
            uuid.UUID(r.split(":", 1)[1]) for r in target_refs if r.startswith("vault:")
        ]
        entity_ids = [
            uuid.UUID(r.split(":", 1)[1]) for r in target_refs if r.startswith("entity:")
        ]
        remaining = 0
        if vault_ids:
            remaining += int(
                (
                    await db.execute(
                        select(func.count(TokenVaultEntry.id)).where(
                            TokenVaultEntry.tenant_id == tenant_id,
                            TokenVaultEntry.id.in_(vault_ids),
                            TokenVaultEntry.status != VaultEntryStatus.ERASED.value,
                        )
                    )
                ).scalar_one()
                or 0
            )
        if entity_ids:
            remaining += int(
                (
                    await db.execute(
                        select(func.count(SessionEntity.id)).where(
                            SessionEntity.tenant_id == tenant_id,
                            SessionEntity.id.in_(entity_ids),
                        )
                    )
                ).scalar_one()
                or 0
            )
        if remaining == 0:
            return AdapterVerifyResult(
                status=VerificationStatus.DELETED_AND_VERIFIED,
                verification_method="sql_count_zero",
                safe_metadata={
                    "checked_refs": len(target_refs),
                    "remaining": 0,
                    "ts": str(datetime.now(UTC)),
                },
            )
        return AdapterVerifyResult(
            status=VerificationStatus.VERIFICATION_FAILED,
            verification_method="sql_count_zero",
            safe_metadata={"checked_refs": len(target_refs), "remaining": remaining},
            failure_category="residual_vault_records_found",
        )
