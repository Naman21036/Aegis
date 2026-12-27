"""Tenant-scoped versioned privacy policy ORM models (Phase 5)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class PolicyStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    INACTIVE = "inactive"
    ARCHIVED = "archived"


class PolicyAction(StrEnum):
    ALLOW = "ALLOW"
    MASK = "MASK"
    REDACT = "REDACT"
    TOKENIZE = "TOKENIZE"
    BLOCK = "BLOCK"
    REVIEW = "REVIEW"


def utcnow() -> datetime:
    return datetime.now(UTC)


class PrivacyPolicy(Base):
    """Logical tenant-scoped privacy policy pointing to its latest version number."""

    __tablename__ = "privacy_policies"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_privacy_policies_tenant_id_id"),
        UniqueConstraint("tenant_id", "name", name="uq_privacy_policies_tenant_name"),
        Index("ix_privacy_policies_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=PolicyStatus.ACTIVE.value
    )
    current_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_by: Mapped[str] = mapped_column(String(200), nullable=False)
    updated_by: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class PrivacyPolicyVersion(Base):
    """Immutable snapshot of one version of a privacy policy."""

    __tablename__ = "privacy_policy_versions"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "policy_id",
            "version",
            name="uq_policy_versions_tenant_policy_ver",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "policy_id"],
            ["privacy_policies.tenant_id", "privacy_policies.id"],
            name="fk_policy_versions_tenant_policy",
            ondelete="CASCADE",
        ),
        Index("ix_policy_versions_policy_ver", "policy_id", "version"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    policy_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    default_action: Mapped[str] = mapped_column(
        String(32), nullable=False, default=PolicyAction.TOKENIZE.value
    )
    rules: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    created_by: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
