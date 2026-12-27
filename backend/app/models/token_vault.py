"""Encrypted TokenVault ORM model (AES-256-GCM ciphertext + key version)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import (
    DateTime,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class VaultEntryStatus(StrEnum):
    ACTIVE = "active"
    EXPIRED = "expired"
    ERASED = "erased"


def utcnow() -> datetime:
    return datetime.now(UTC)


class TokenVaultEntry(Base):
    """Stores encrypted original values bound to tenant, session, and token context."""

    __tablename__ = "token_vault"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "session_id",
            "session_entity_id",
            name="uq_token_vault_scope_entity",
        ),
        UniqueConstraint(
            "tenant_id",
            "session_id",
            "token",
            name="uq_token_vault_scope_token",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "session_id", "session_entity_id"],
            ["session_entities.tenant_id", "session_entities.session_id", "session_entities.id"],
            name="fk_token_vault_scope_session_entities",
            ondelete="CASCADE",
        ),
        Index("ix_token_vault_status_expires_at", "status", "expires_at"),
        Index("ix_token_vault_key_version_status", "encryption_key_version", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    session_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    session_entity_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    token: Mapped[str] = mapped_column(String(64), nullable=False)
    ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    nonce: Mapped[bytes | None] = mapped_column(LargeBinary(12), nullable=True)
    encryption_key_version: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=VaultEntryStatus.ACTIVE.value
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    erased_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
