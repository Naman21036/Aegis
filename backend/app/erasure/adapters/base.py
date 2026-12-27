"""Common protocol and result types for backend erasure adapters."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.erasure import VerificationStatus


@dataclass(frozen=True, slots=True)
class DiscoveredRecord:
    backend: str
    record_category: str
    opaque_record_ref: str
    session_ref: str | None
    deletion_strategy: str
    verification_strategy: str


@dataclass(frozen=True, slots=True)
class AdapterDeleteResult:
    success: bool
    deleted_count: int = 0
    error_code: str | None = None
    retryable: bool = False


@dataclass(frozen=True, slots=True)
class AdapterVerifyResult:
    status: VerificationStatus
    verification_method: str
    safe_metadata: dict[str, Any] = field(default_factory=dict)
    failure_category: str | None = None


class ErasureAdapter(Protocol):
    backend_name: str

    async def discover(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        subject_ref: str,
        target_session_id: uuid.UUID | None,
    ) -> list[DiscoveredRecord]: ...

    async def delete(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        target_refs: list[str],
    ) -> AdapterDeleteResult: ...

    async def verify(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        target_refs: list[str],
    ) -> AdapterVerifyResult: ...
