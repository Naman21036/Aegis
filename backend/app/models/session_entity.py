"""Pseudonymous SessionEntity registry ORM model (no plaintext PII)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKeyConstraint,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class SessionEntity(Base):
    """Stores pseudonymous entity metadata scoped to one tenant and session."""

    __tablename__ = "session_entities"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "session_id",
            "id",
            name="uq_session_entities_scope_id",
        ),
        UniqueConstraint(
            "tenant_id",
            "session_id",
            "entity_type",
            "entity_fingerprint",
            "hmac_key_version",
            name="uq_session_entities_scoped_fingerprint",
        ),
        UniqueConstraint(
            "tenant_id",
            "session_id",
            "token",
            name="uq_session_entities_session_token",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "session_id"],
            ["privacy_sessions.tenant_id", "privacy_sessions.id"],
            name="fk_session_entities_tenant_session_privacy_sessions",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    session_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    token: Mapped[str] = mapped_column(String(64), nullable=False)
    entity_fingerprint: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    hmac_key_version: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    occurrence_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    relationships: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
