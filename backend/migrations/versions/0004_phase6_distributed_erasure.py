"""Phase 6 schema: distributed erasure engine, manifests, tasks, retention, legal holds.

Revision ID: 0004_phase6_erasure
Revises: 0003_phase5_policy_audit
Create Date: 2026-12-28
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_phase6_erasure"
down_revision: str | Sequence[str] | None = "0003_phase5_policy_audit"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "erasure_requests",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("idempotency_key", sa.String(length=200), nullable=False),
        sa.Column("requesting_actor", sa.String(length=200), nullable=False),
        sa.Column("subject_ref", sa.String(length=255), nullable=False),
        sa.Column("target_session_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("scope_type", sa.String(length=32), nullable=False),
        sa.Column("reason_category", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=64), nullable=False),
        sa.Column("verification_status", sa.String(length=64), nullable=False),
        sa.Column("retention_status", sa.String(length=64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["organizations.id"],
            name=op.f("fk_erasure_requests_tenant_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_erasure_requests")),
        sa.UniqueConstraint("tenant_id", "id", name="uq_erasure_requests_tenant_id_id"),
        sa.UniqueConstraint(
            "tenant_id", "idempotency_key", name="uq_erasure_requests_idempotency"
        ),
    )
    op.create_index(
        "ix_erasure_requests_tenant_status",
        "erasure_requests",
        ["tenant_id", "status"],
        unique=False,
    )

    op.create_table(
        "erasure_state_transitions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("erasure_request_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("from_status", sa.String(length=64), nullable=True),
        sa.Column("to_status", sa.String(length=64), nullable=False),
        sa.Column("actor", sa.String(length=200), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "erasure_request_id"],
            ["erasure_requests.tenant_id", "erasure_requests.id"],
            name="fk_erasure_transitions_tenant_req",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_erasure_state_transitions")),
    )
    op.create_index(
        "ix_erasure_transitions_req_time",
        "erasure_state_transitions",
        ["erasure_request_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "erasure_manifests",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("erasure_request_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("backend", sa.String(length=64), nullable=False),
        sa.Column("record_category", sa.String(length=64), nullable=False),
        sa.Column("opaque_record_ref", sa.String(length=255), nullable=False),
        sa.Column("session_ref", sa.String(length=128), nullable=True),
        sa.Column("deletion_strategy", sa.String(length=64), nullable=False),
        sa.Column("verification_strategy", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "erasure_request_id"],
            ["erasure_requests.tenant_id", "erasure_requests.id"],
            name="fk_erasure_manifests_tenant_req",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_erasure_manifests")),
    )
    op.create_index(
        "ix_erasure_manifests_req_backend",
        "erasure_manifests",
        ["erasure_request_id", "backend"],
        unique=False,
    )

    op.create_table(
        "erasure_tasks",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("erasure_request_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("backend", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column("target_refs", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=64), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("last_error_code", sa.String(length=128), nullable=True),
        sa.Column("deleted_count", sa.Integer(), nullable=False),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["tenant_id", "erasure_request_id"],
            ["erasure_requests.tenant_id", "erasure_requests.id"],
            name="fk_erasure_tasks_tenant_req",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_erasure_tasks")),
        sa.UniqueConstraint("idempotency_key", name="uq_erasure_tasks_idempotency"),
    )
    op.create_index(
        "ix_erasure_tasks_status_retry",
        "erasure_tasks",
        ["status", "next_retry_at"],
        unique=False,
    )
    op.create_index(
        "ix_erasure_tasks_req_backend",
        "erasure_tasks",
        ["erasure_request_id", "backend"],
        unique=False,
    )

    op.create_table(
        "erasure_verifications",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("erasure_request_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("backend", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=64), nullable=False),
        sa.Column("verification_method", sa.String(length=128), nullable=False),
        sa.Column("safe_metadata", sa.JSON(), nullable=False),
        sa.Column("failure_category", sa.String(length=128), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "erasure_request_id"],
            ["erasure_requests.tenant_id", "erasure_requests.id"],
            name="fk_erasure_verifications_tenant_req",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_erasure_verifications")),
    )
    op.create_index(
        "ix_erasure_verifications_req_backend",
        "erasure_verifications",
        ["erasure_request_id", "backend"],
        unique=False,
    )

    op.create_table(
        "retention_policies",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("scope_type", sa.String(length=32), nullable=False),
        sa.Column("min_retention_seconds", sa.Integer(), nullable=False),
        sa.Column("reason_category", sa.String(length=128), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["organizations.id"],
            name=op.f("fk_retention_policies_tenant_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_retention_policies")),
        sa.UniqueConstraint("tenant_id", "scope_type", name="uq_retention_policies_tenant_scope"),
    )

    op.create_table(
        "legal_holds",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("subject_ref", sa.String(length=255), nullable=True),
        sa.Column("session_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("reason_category", sa.String(length=128), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.String(length=200), nullable=False),
        sa.Column("released_by", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["organizations.id"],
            name=op.f("fk_legal_holds_tenant_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_legal_holds")),
    )
    op.create_index("ix_legal_holds_tenant_active", "legal_holds", ["tenant_id", "active"])


def downgrade() -> None:
    op.drop_index("ix_legal_holds_tenant_active", table_name="legal_holds")
    op.drop_table("legal_holds")
    op.drop_table("retention_policies")
    op.drop_index("ix_erasure_verifications_req_backend", table_name="erasure_verifications")
    op.drop_table("erasure_verifications")
    op.drop_index("ix_erasure_tasks_req_backend", table_name="erasure_tasks")
    op.drop_index("ix_erasure_tasks_status_retry", table_name="erasure_tasks")
    op.drop_table("erasure_tasks")
    op.drop_index("ix_erasure_manifests_req_backend", table_name="erasure_manifests")
    op.drop_table("erasure_manifests")
    op.drop_index("ix_erasure_transitions_req_time", table_name="erasure_state_transitions")
    op.drop_table("erasure_state_transitions")
    op.drop_index("ix_erasure_requests_tenant_status", table_name="erasure_requests")
    op.drop_table("erasure_requests")
