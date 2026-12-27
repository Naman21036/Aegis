"""Namespaced Redis cache erasure adapter (never uses unsafe broad wildcards)."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.redis import RedisManager
from app.erasure.adapters.base import (
    AdapterDeleteResult,
    AdapterVerifyResult,
    DiscoveredRecord,
)
from app.models.erasure import VerificationStatus


class RedisErasureAdapter:
    """Deletes exact tenant/session/subject namespaced cache keys from Redis."""

    backend_name = "redis"

    def __init__(self, redis_manager: RedisManager) -> None:
        self._redis = redis_manager

    def _candidate_keys(
        self,
        *,
        tenant_id: uuid.UUID,
        subject_ref: str,
        target_session_id: uuid.UUID | None,
    ) -> list[str]:
        keys = [self._redis.key("tenant", str(tenant_id), "subject", subject_ref)]
        if target_session_id is not None:
            keys.append(
                self._redis.key("tenant", str(tenant_id), "session", str(target_session_id))
            )
        return keys

    async def discover(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        subject_ref: str,
        target_session_id: uuid.UUID | None,
    ) -> list[DiscoveredRecord]:
        del db
        if self._redis._client is None:
            return []
        found: list[DiscoveredRecord] = []
        for key in self._candidate_keys(
            tenant_id=tenant_id,
            subject_ref=subject_ref,
            target_session_id=target_session_id,
        ):
            try:
                exists = await self._redis.client.exists(key)
            except Exception:
                # Skip unreachable key safely; orchestrator will surface Redis failure on delete
                exists = 0
            if exists:
                found.append(
                    DiscoveredRecord(
                        backend=self.backend_name,
                        record_category="ephemeral_cache_key",
                        opaque_record_ref=key,
                        session_ref=str(target_session_id) if target_session_id else None,
                        deletion_strategy="redis_del_exact_key",
                        verification_strategy="redis_exists_zero",
                    )
                )
        return found

    async def delete(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        target_refs: list[str],
    ) -> AdapterDeleteResult:
        del db, tenant_id
        if not target_refs:
            return AdapterDeleteResult(success=True, deleted_count=0)
        try:
            deleted = await self._redis.client.delete(*target_refs)
            return AdapterDeleteResult(success=True, deleted_count=int(deleted))
        except Exception:
            return AdapterDeleteResult(
                success=False, error_code="redis_delete_error", retryable=True
            )

    async def verify(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        target_refs: list[str],
    ) -> AdapterVerifyResult:
        del db, tenant_id
        if not target_refs:
            return AdapterVerifyResult(
                status=VerificationStatus.NOT_FOUND,
                verification_method="redis_exists_zero",
                safe_metadata={"checked_refs": 0},
            )
        try:
            remaining = 0
            for key in target_refs:
                if await self._redis.client.exists(key):
                    remaining += 1
        except Exception:
            return AdapterVerifyResult(
                status=VerificationStatus.VERIFICATION_FAILED,
                verification_method="redis_exists_zero",
                failure_category="redis_verify_error",
            )
        if remaining == 0:
            return AdapterVerifyResult(
                status=VerificationStatus.DELETED_AND_VERIFIED,
                verification_method="redis_exists_zero",
                safe_metadata={"checked_refs": len(target_refs), "remaining": 0},
            )
        return AdapterVerifyResult(
            status=VerificationStatus.VERIFICATION_FAILED,
            verification_method="redis_exists_zero",
            safe_metadata={"checked_refs": len(target_refs), "remaining": remaining},
            failure_category="redis_keys_still_present",
        )
