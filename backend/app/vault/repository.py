"""Secure TokenVault repository with AES-256-GCM and AAD binding."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.encryption import build_vault_aad, decrypt_vault_value, encrypt_vault_value
from app.core.exceptions import ConflictError, NotFoundError
from app.models.token_vault import TokenVaultEntry, VaultEntryStatus
from app.vault.key_manager import KeyManager

logger = logging.getLogger(__name__)


class VaultRepository:
    """Stores and narrowly decrypts session-scoped token mappings."""

    def __init__(self, key_manager: KeyManager) -> None:
        self._keys = key_manager

    async def store_mapping(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
        session_entity_id: uuid.UUID,
        entity_type: str,
        token: str,
        original_value: str,
        expires_at: datetime,
    ) -> TokenVaultEntry:
        """Encrypt and persist a single token -> original_value mapping."""
        key_version, aes_key = self._keys.get_active_encryption_key()
        aad = build_vault_aad(
            tenant_id=str(tenant_id),
            session_id=str(session_id),
            entity_type=entity_type,
            token=token,
            key_version=key_version,
        )
        encrypted = encrypt_vault_value(aes_key=aes_key, plaintext=original_value, aad=aad)

        entry = TokenVaultEntry(
            tenant_id=tenant_id,
            session_id=session_id,
            session_entity_id=session_entity_id,
            entity_type=entity_type.upper(),
            token=token,
            ciphertext=encrypted.ciphertext,
            nonce=encrypted.nonce,
            encryption_key_version=key_version,
            status=VaultEntryStatus.ACTIVE.value,
            expires_at=expires_at,
        )
        db.add(entry)
        await db.flush()
        return entry

    async def decrypt_mapping_for_authorized_scope(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
        token: str,
        actor_reference: str,
    ) -> str:
        """Narrowly authorized internal detokenization operation.

        Caller MUST have already verified tenant, user, session ownership, and
        active lifecycle status. Never logs the decrypted plaintext value.
        """
        stmt = select(TokenVaultEntry).where(
            TokenVaultEntry.tenant_id == tenant_id,
            TokenVaultEntry.session_id == session_id,
            TokenVaultEntry.token == token,
        )
        entry = (await db.execute(stmt)).scalar_one_or_none()
        if entry is None:
            raise NotFoundError("Token mapping not found.")

        if entry.status != VaultEntryStatus.ACTIVE.value or entry.erased_at is not None:
            raise ConflictError("Token mapping is not active.")
        if entry.ciphertext is None or entry.nonce is None:
            raise ConflictError("Token mapping payload is unavailable.")

        aes_key = self._keys.get_encryption_key(entry.encryption_key_version)
        aad = build_vault_aad(
            tenant_id=str(entry.tenant_id),
            session_id=str(entry.session_id),
            entity_type=entry.entity_type,
            token=entry.token,
            key_version=entry.encryption_key_version,
        )
        plaintext = decrypt_vault_value(
            aes_key=aes_key,
            ciphertext=entry.ciphertext,
            nonce=entry.nonce,
            aad=aad,
        )

        # Privacy-safe privileged access audit log (never logs decrypted value)
        logger.info(
            "Privileged vault detokenization executed",
            extra={
                "extra_fields": {
                    "event": "privileged_vault_detokenize",
                    "tenant_id": str(tenant_id),
                    "session_id": str(session_id),
                    "entity_type": entry.entity_type,
                    "token": entry.token,
                    "encryption_key_version": entry.encryption_key_version,
                    "actor": actor_reference,
                }
            },
        )
        return plaintext

    async def erase_session_entries(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
    ) -> int:
        """Idempotently clear ciphertext/nonce and mark vault entries erased."""
        now = datetime.now(UTC)
        stmt = (
            update(TokenVaultEntry)
            .where(
                TokenVaultEntry.tenant_id == tenant_id,
                TokenVaultEntry.session_id == session_id,
                TokenVaultEntry.status != VaultEntryStatus.ERASED.value,
            )
            .values(
                ciphertext=None,
                nonce=None,
                status=VaultEntryStatus.ERASED.value,
                erased_at=now,
            )
        )
        result = await db.execute(stmt)
        await db.flush()
        return int(result.rowcount or 0)  # type: ignore[attr-defined]
