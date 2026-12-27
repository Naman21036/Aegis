"""Session Privacy Manager coordinating detection, tokenization, vault, and cleanup."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.detection.engine import DetectionEngine
from app.models.privacy_session import SessionStatus
from app.models.session_entity import SessionEntity
from app.services.session_service import get_owned_session
from app.session.entity_registry import EntityRegistry
from app.session.isolation import require_active_owned_session
from app.vault.key_manager import KeyManager
from app.vault.repository import VaultRepository


@dataclass(frozen=True, slots=True)
class TokenizedSpanSummary:
    entity_type: str
    token: str
    reused: bool


@dataclass(frozen=True, slots=True)
class TokenizationResult:
    sanitized_text: str
    replacements: list[TokenizedSpanSummary]
    degraded: bool


class SessionPrivacyManager:
    """High-level coordinator for session-scoped pseudonymization and vault operations."""

    def __init__(self, key_manager: KeyManager, detection_engine: DetectionEngine) -> None:
        self.key_manager = key_manager
        self.vault_repo = VaultRepository(key_manager)
        self.registry = EntityRegistry(key_manager, self.vault_repo)
        self.detection_engine = detection_engine

    async def tokenize_text(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
        text: str,
        external_user_ref: str | None = None,
        language: str = "auto",
    ) -> TokenizationResult:
        """Detect PII in text, register/reuse session tokens, and replace offsets safely."""
        session_obj, _ = await require_active_owned_session(
            db,
            tenant_id=tenant_id,
            session_id=session_id,
            external_user_ref=external_user_ref,
        )

        detection = self.detection_engine.detect(text, language=language)
        if not detection.entities:
            return TokenizationResult(
                sanitized_text=text,
                replacements=[],
                degraded=detection.degraded,
            )

        # Register/resolve tokens in reading order for deterministic numbering (001, 002, ...)
        span_tokens: list[tuple[int, int, str]] = []
        summaries: list[TokenizedSpanSummary] = []

        for span in detection.entities:
            original_value = text[span.start : span.end]
            entity, created = await self.registry.register_or_get(
                db,
                tenant_id=tenant_id,
                session_id=session_id,
                entity_type=span.entity_type.value,
                original_value=original_value,
                confidence=span.confidence,
                expires_at=session_obj.expires_at,
            )
            span_tokens.append((span.start, span.end, entity.token))
            summaries.append(
                TokenizedSpanSummary(
                    entity_type=entity.entity_type,
                    token=entity.token,
                    reused=not created,
                )
            )

        await db.commit()

        # Replace from right to left so earlier offsets remain exact
        sanitized = text
        for start, end, token in sorted(span_tokens, key=lambda item: item[0], reverse=True):
            sanitized = sanitized[:start] + token + sanitized[end:]

        return TokenizationResult(
            sanitized_text=sanitized,
            replacements=summaries,
            degraded=detection.degraded,
        )

    async def list_session_entities(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
        external_user_ref: str | None = None,
    ) -> list[SessionEntity]:
        """Return safe pseudonymous entity metadata for an owned session."""
        await get_owned_session(
            db,
            tenant_id=tenant_id,
            session_id=session_id,
            external_user_ref=external_user_ref,
            require_active=False,
        )
        return await self.registry.list_entities(
            db,
            tenant_id=tenant_id,
            session_id=session_id,
        )

    async def detokenize_value(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
        token: str,
        actor_reference: str,
        external_user_ref: str | None = None,
    ) -> str:
        """Internal-only, narrowly authorized detokenization.

        Never exposed as a general-purpose public API endpoint.
        """
        await require_active_owned_session(
            db,
            tenant_id=tenant_id,
            session_id=session_id,
            external_user_ref=external_user_ref,
        )
        return await self.vault_repo.decrypt_mapping_for_authorized_scope(
            db,
            tenant_id=tenant_id,
            session_id=session_id,
            token=token,
            actor_reference=actor_reference,
        )

    async def cleanup_session_mappings(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
        external_user_ref: str | None = None,
    ) -> int:
        """Idempotently erase vault ciphertexts and mark session erased."""
        session_obj, _ = await get_owned_session(
            db,
            tenant_id=tenant_id,
            session_id=session_id,
            external_user_ref=external_user_ref,
            require_active=False,
        )
        erased_count = await self.vault_repo.erase_session_entries(
            db,
            tenant_id=tenant_id,
            session_id=session_id,
        )
        now = datetime.now(UTC)
        if session_obj.status != SessionStatus.ERASED.value:
            session_obj.status = SessionStatus.ERASED.value
            if session_obj.closed_at is None:
                session_obj.closed_at = now
            session_obj.updated_at = now
        await db.commit()
        return erased_count
