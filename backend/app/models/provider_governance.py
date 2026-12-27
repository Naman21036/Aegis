"""Provider governance and live verification ORM models (Phase 5)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class RetentionStatus(StrEnum):
    UNKNOWN = "unknown"
    VERIFIED_FROM_DOCS = "verified_from_docs"
    VERIFIED_CONTRACT = "verified_contract"
    ADMIN_CONFIGURED = "admin_configured"


def utcnow() -> datetime:
    return datetime.now(UTC)


class ProviderConfiguration(Base):
    """Tenant-scoped external LLM provider governance metadata."""

    __tablename__ = "provider_configurations"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "provider_name",
            name="uq_provider_configs_tenant_provider",
        ),
        Index("ix_provider_configs_tenant_enabled", "tenant_id", "enabled"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider_name: Mapped[str] = mapped_column(String(64), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    approved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    supported_classifications: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, default=lambda: ["public", "internal", "confidential"]
    )
    supports_vision: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    retention_status: Mapped[str] = mapped_column(
        String(64), nullable=False, default=RetentionStatus.UNKNOWN.value
    )
    retention_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_processing_acknowledged: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    config_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_by: Mapped[str] = mapped_column(String(200), nullable=False, default="system")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class ProviderVerification(Base):
    """Records controlled live provider verification attempts (never stores secrets)."""

    __tablename__ = "provider_verifications"
    __table_args__ = (
        Index("ix_provider_verifications_tenant_time", "tenant_id", "verified_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider_name: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(64), nullable=False)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_category: Mapped[str | None] = mapped_column(String(128), nullable=True)
    verified_by: Mapped[str] = mapped_column(String(200), nullable=False)
    verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
