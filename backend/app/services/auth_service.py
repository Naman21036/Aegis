"""Tenant-scoped API credential authentication and management service."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import (
    GeneratedApiKey,
    compute_api_key_digest,
    generate_api_key,
    is_valid_api_key_format,
    verify_api_key_digest,
)
from app.models.api_key import ApiKey, ApiKeyStatus
from app.models.organization import Organization, OrganizationStatus


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


@dataclass(frozen=True, slots=True)
class AuthenticatedTenant:
    """Verified tenant identity resolved from a valid API credential."""

    tenant_id: uuid.UUID
    api_key_id: uuid.UUID
    scopes: frozenset[str]

    def has_scope(self, scope: str) -> bool:
        return scope in self.scopes or "*" in self.scopes


async def create_api_key(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    label: str,
    scopes: list[str],
    secret_key: str,
    expires_at: datetime | None = None,
) -> tuple[ApiKey, GeneratedApiKey]:
    """Create and persist a hashed API key for a tenant."""
    generated = generate_api_key(secret_key)
    record = ApiKey(
        tenant_id=tenant_id,
        key_prefix=generated.key_prefix,
        key_hash=generated.key_hash,
        label=label,
        scopes=scopes,
        status=ApiKeyStatus.ACTIVE.value,
        expires_at=expires_at,
    )
    db.add(record)
    await db.flush()
    return record, generated


async def revoke_api_key(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    api_key_id: uuid.UUID,
) -> ApiKey | None:
    """Revoke an existing tenant API key."""
    result = await db.execute(
        select(ApiKey).where(ApiKey.id == api_key_id, ApiKey.tenant_id == tenant_id)
    )
    record = result.scalar_one_or_none()
    if record is None:
        return None
    record.status = ApiKeyStatus.REVOKED.value
    record.revoked_at = datetime.now(UTC)
    await db.flush()
    return record


async def authenticate_api_key(
    db: AsyncSession,
    *,
    raw_key: str,
    secret_key: str,
) -> AuthenticatedTenant:
    """Validate a raw API credential and return its authoritative tenant context."""
    if not is_valid_api_key_format(raw_key):
        raise UnauthorizedError("Invalid authentication credentials.")

    digest = compute_api_key_digest(raw_key, secret_key)
    result = await db.execute(
        select(ApiKey, Organization)
        .join(Organization, Organization.id == ApiKey.tenant_id)
        .where(ApiKey.key_hash == digest)
    )
    row = result.first()
    if row is None:
        raise UnauthorizedError("Invalid authentication credentials.")

    api_key, org = row
    if not verify_api_key_digest(raw_key, api_key.key_hash, secret_key):
        raise UnauthorizedError("Invalid authentication credentials.")

    now = datetime.now(UTC)
    if api_key.status != ApiKeyStatus.ACTIVE.value or api_key.revoked_at is not None:
        raise UnauthorizedError("Authentication credential is inactive or revoked.")
    if api_key.expires_at is not None and _as_utc(api_key.expires_at) <= now:
        raise UnauthorizedError("Authentication credential has expired.")
    if org.status != OrganizationStatus.ACTIVE.value:
        raise ForbiddenError("Tenant account is not active.")

    api_key.last_used_at = now
    await db.commit()

    return AuthenticatedTenant(
        tenant_id=api_key.tenant_id,
        api_key_id=api_key.id,
        scopes=frozenset(api_key.scopes),
    )
