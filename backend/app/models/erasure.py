"""Distributed erasure, manifest, state history, retention, and legal-hold models (Phase 6)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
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


class ErasureScope(StrEnum):
    SUBJECT = "subject"
    SESSION = "session"
    RECORD = "record"
    ADMIN = "admin"


class ErasureStatus(StrEnum):
    REQUESTED = "REQUESTED"
    VALIDATING = "VALIDATING"
    REJECTED = "REJECTED"
    BLOCKED_BY_RETENTION = "BLOCKED_BY_RETENTION"
    MANIFEST_GENERATED = "MANIFEST_GENERATED"
    QUEUED = "QUEUED"
    IN_PROGRESS = "IN_PROGRESS"
    PARTIALLY_COMPLETED = "PARTIALLY_COMPLETED"
    FAILED = "FAILED"
    VERIFYING = "VERIFYING"
    COMPLETED = "COMPLETED"


class TaskStatus(StrEnum):
    PENDING = "PENDING"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    RETRY_SCHEDULED = "RETRY_SCHEDULED"
    TERMINAL_FAILURE = "TERMINAL_FAILURE"
    BLOCKED_BY_RETENTION = "BLOCKED_BY_RETENTION"


class VerificationStatus(StrEnum):
    DELETED_AND_VERIFIED = "DELETED_AND_VERIFIED"
    NOT_FOUND = "NOT_FOUND"
    DELETION_FAILED = "DELETION_FAILED"
    VERIFICATION_FAILED = "VERIFICATION_FAILED"
    PENDING_VERIFICATION = "PENDING_VERIFICATION"
    BLOCKED_BY_RETENTION = "BLOCKED_BY_RETENTION"


def utcnow() -> datetime:
    return datetime.now(UTC)


class ErasureRequest(Base):
    """Authoritative PostgreSQL record for a distributed erasure workflow."""

    __tablename__ = "erasure_requests"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_erasure_requests_tenant_id_id"),
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_erasure_requests_idempotency"),
        Index("ix_erasure_requests_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    idempotency_key: Mapped[str] = mapped_column(String(200), nullable=False)
    requesting_actor: Mapped[str] = mapped_column(String(200), nullable=False)
    subject_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    target_session_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    scope_type: Mapped[str] = mapped_column(String(32), nullable=False)
    reason_category: Mapped[str] = mapped_column(
        String(128), nullable=False, default="user_request"
    )
    status: Mapped[str] = mapped_column(
        String(64), nullable=False, default=ErasureStatus.REQUESTED.value
    )
    verification_status: Mapped[str] = mapped_column(
        String(64), nullable=False, default=VerificationStatus.PENDING_VERIFICATION.value
    )
    retention_status: Mapped[str] = mapped_column(String(64), nullable=False, default="clear")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ErasureStateTransition(Base):
    """Immutable audit trail of every erasure request state transition."""

    __tablename__ = "erasure_state_transitions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "erasure_request_id"],
            ["erasure_requests.tenant_id", "erasure_requests.id"],
            name="fk_erasure_transitions_tenant_req",
            ondelete="CASCADE",
        ),
        Index("ix_erasure_transitions_req_time", "erasure_request_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    erasure_request_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    to_status: Mapped[str] = mapped_column(String(64), nullable=False)
    actor: Mapped[str] = mapped_column(String(200), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class ErasureManifestEntry(Base):
    """Safe manifest entry enumerating a discovered backend record (NO raw PII)."""

    __tablename__ = "erasure_manifests"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "erasure_request_id"],
            ["erasure_requests.tenant_id", "erasure_requests.id"],
            name="fk_erasure_manifests_tenant_req",
            ondelete="CASCADE",
        ),
        Index("ix_erasure_manifests_req_backend", "erasure_request_id", "backend"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    erasure_request_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    backend: Mapped[str] = mapped_column(String(64), nullable=False)
    record_category: Mapped[str] = mapped_column(String(64), nullable=False)
    opaque_record_ref: Mapped[str] = mapped_column(String(255), nullable=False)
    session_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    deletion_strategy: Mapped[str] = mapped_column(String(64), nullable=False)
    verification_strategy: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(64), nullable=False, default=TaskStatus.PENDING.value
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class ErasureTask(Base):
    """Durable, idempotent per-backend erasure execution task."""

    __tablename__ = "erasure_tasks"
    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_erasure_tasks_idempotency"),
        ForeignKeyConstraint(
            ["tenant_id", "erasure_request_id"],
            ["erasure_requests.tenant_id", "erasure_requests.id"],
            name="fk_erasure_tasks_tenant_req",
            ondelete="CASCADE",
        ),
        Index("ix_erasure_tasks_status_retry", "status", "next_retry_at"),
        Index("ix_erasure_tasks_req_backend", "erasure_request_id", "backend"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    erasure_request_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    backend: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False)
    target_refs: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(
        String(64), nullable=False, default=TaskStatus.PENDING.value
    )
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    last_error_code: Mapped[str | None] = mapped_column(String(128), nullable=True)
    deleted_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ErasureVerification(Base):
    """Independent post-deletion verification outcome per backend."""

    __tablename__ = "erasure_verifications"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "erasure_request_id"],
            ["erasure_requests.tenant_id", "erasure_requests.id"],
            name="fk_erasure_verifications_tenant_req",
            ondelete="CASCADE",
        ),
        Index("ix_erasure_verifications_req_backend", "erasure_request_id", "backend"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    erasure_request_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    backend: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(64), nullable=False)
    verification_method: Mapped[str] = mapped_column(String(128), nullable=False)
    safe_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    failure_category: Mapped[str | None] = mapped_column(String(128), nullable=True)
    verified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class RetentionPolicy(Base):
    """Tenant-scoped minimum retention rule evaluated prior to erasure."""

    __tablename__ = "retention_policies"
    __table_args__ = (
        UniqueConstraint("tenant_id", "scope_type", name="uq_retention_policies_tenant_scope"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    scope_type: Mapped[str] = mapped_column(String(32), nullable=False)
    min_retention_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reason_category: Mapped[str] = mapped_column(
        String(128), nullable=False, default="org_policy"
    )
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class LegalHold(Base):
    """Active legal hold blocking deletion of matching subject or session records."""

    __tablename__ = "legal_holds"
    __table_args__ = (
        Index("ix_legal_holds_tenant_active", "tenant_id", "active"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    subject_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    session_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    reason_category: Mapped[str] = mapped_column(String(128), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[str] = mapped_column(String(200), nullable=False)
    released_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
