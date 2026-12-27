"""Session-scoped pseudonymous EntityRegistry with concurrency-safe token allocation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.encryption import compute_entity_fingerprint
from app.models.session_entity import SessionEntity
from app.vault.key_manager import KeyManager
from app.vault.repository import VaultRepository

_TOKEN_PREFIX_MAP: dict[str, str] = {
    "LOCATION": "CITY",
}
_MAX_REGISTER_RETRIES = 6


def format_session_token(entity_type: str, sequence_number: int) -> str:
    """Format a non-identifying session-scoped token label (e.g., PERSON_001)."""
    prefix = _TOKEN_PREFIX_MAP.get(entity_type.upper(), entity_type.upper())
    return f"{prefix}_{sequence_number:03d}"


class EntityRegistry:
    """Manages session-scoped pseudonymous entities and coordinates vault writes."""

    def __init__(self, key_manager: KeyManager, vault_repo: VaultRepository) -> None:
        self._keys = key_manager
        self._vault = vault_repo

    async def register_or_get(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
        entity_type: str,
        original_value: str,
        confidence: float,
        expires_at: datetime,
    ) -> tuple[SessionEntity, bool]:
        """Resolve an existing token or atomically register a new entity + vault entry.

        Returns (SessionEntity, created_new).
        Uses SAVEPOINTs and unique constraints to stay concurrency-safe without
        leaving orphaned registry or vault rows.
        """
        etype = entity_type.upper()
        hmac_version, hmac_key = self._keys.get_active_hmac_key()
        fingerprint = compute_entity_fingerprint(
            hmac_key=hmac_key,
            tenant_id=str(tenant_id),
            session_id=str(session_id),
            entity_type=etype,
            value=original_value,
        )

        lookup_stmt = select(SessionEntity).where(
            SessionEntity.tenant_id == tenant_id,
            SessionEntity.session_id == session_id,
            SessionEntity.entity_type == etype,
            SessionEntity.entity_fingerprint == fingerprint,
            SessionEntity.hmac_key_version == hmac_version,
        )

        for attempt in range(_MAX_REGISTER_RETRIES):
            existing = (await db.execute(lookup_stmt)).scalar_one_or_none()
            if existing is not None:
                existing.occurrence_count += 1
                existing.confidence = max(existing.confidence, confidence)
                existing.last_seen_at = datetime.now(UTC)
                await db.flush()
                return existing, False

            count_stmt = select(func.count(SessionEntity.id)).where(
                SessionEntity.tenant_id == tenant_id,
                SessionEntity.session_id == session_id,
                SessionEntity.entity_type == etype,
            )
            current_count = int((await db.execute(count_stmt)).scalar_one() or 0)
            token = format_session_token(etype, current_count + 1 + attempt)

            entity = SessionEntity(
                tenant_id=tenant_id,
                session_id=session_id,
                entity_type=etype,
                token=token,
                entity_fingerprint=fingerprint,
                hmac_key_version=hmac_version,
                confidence=confidence,
                occurrence_count=1,
                relationships={},
            )
            try:
                async with db.begin_nested():
                    db.add(entity)
                    await db.flush()
                    await self._vault.store_mapping(
                        db,
                        tenant_id=tenant_id,
                        session_id=session_id,
                        session_entity_id=entity.id,
                        entity_type=etype,
                        token=token,
                        original_value=original_value,
                        expires_at=expires_at,
                    )
                return entity, True
            except IntegrityError:
                # Concurrent insert won either the fingerprint or token unique constraint
                continue

        # Final lookup attempt if retries exhausted
        existing = (await db.execute(lookup_stmt)).scalar_one_or_none()
        if existing is not None:
            return existing, False
        raise RuntimeError("Failed to allocate unique session token after retries.")

    async def list_entities(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
    ) -> list[SessionEntity]:
        """List pseudonymous entity metadata (no plaintext, no fingerprints exposed)."""
        stmt = (
            select(SessionEntity)
            .where(
                SessionEntity.tenant_id == tenant_id,
                SessionEntity.session_id == session_id,
            )
            .order_by(SessionEntity.first_seen_at.asc(), SessionEntity.token.asc())
        )
        return list((await db.execute(stmt)).scalars().all())
