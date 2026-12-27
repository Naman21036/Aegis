"""Phase 5 schema: policies, versions, audit_events, lineage, provider governance.

Revision ID: 0003_phase5_policy_audit
Revises: 0002_phase3_session_vault
Create Date: 2026-12-28
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_phase5_policy_audit"
down_revision: str | Sequence[str] | None = "0002_phase3_session_vault"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "privacy_policies",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("current_version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.String(length=200), nullable=False),
        sa.Column("updated_by", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["organizations.id"],
            name=op.f("fk_privacy_policies_tenant_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_privacy_policies")),
        sa.UniqueConstraint("tenant_id", "id", name="uq_privacy_policies_tenant_id_id"),
        sa.UniqueConstraint("tenant_id", "name", name="uq_privacy_policies_tenant_name"),
    )
    op.create_index(
        "ix_privacy_policies_tenant_status",
        "privacy_policies",
        ["tenant_id", "status"],
        unique=False,
    )

    op.create_table(
        "privacy_policy_versions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("default_action", sa.String(length=32), nullable=False),
        sa.Column("rules", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "policy_id"],
            ["privacy_policies.tenant_id", "privacy_policies.id"],
            name="fk_policy_versions_tenant_policy",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_privacy_policy_versions")),
        sa.UniqueConstraint(
            "tenant_id",
            "policy_id",
            "version",
            name="uq_policy_versions_tenant_policy_ver",
        ),
    )
    op.create_index(
        "ix_policy_versions_policy_ver",
        "privacy_policy_versions",
        ["policy_id", "version"],
        unique=False,
    )

    op.create_table(
        "audit_events",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("request_id", sa.String(length=128), nullable=False),
        sa.Column("user_ref", sa.String(length=255), nullable=True),
        sa.Column("session_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("policy_version", sa.Integer(), nullable=True),
        sa.Column("provider", sa.String(length=64), nullable=True),
        sa.Column("model", sa.String(length=128), nullable=True),
        sa.Column("provider_config_version", sa.Integer(), nullable=True),
        sa.Column("operation", sa.String(length=64), nullable=False),
        sa.Column("entity_types", sa.JSON(), nullable=False),
        sa.Column("entity_count", sa.Integer(), nullable=False),
        sa.Column("actions_summary", sa.JSON(), nullable=False),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("reason_category", sa.String(length=128), nullable=True),
        sa.Column("execution_status", sa.String(length=32), nullable=False),
        sa.Column("latency_ms", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["organizations.id"],
            name=op.f("fk_audit_events_tenant_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "policy_id"],
            ["privacy_policies.tenant_id", "privacy_policies.id"],
            name="fk_audit_events_tenant_policy",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_events")),
    )
    op.create_index(
        "ix_audit_events_tenant_created",
        "audit_events",
        ["tenant_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_audit_events_tenant_request_id",
        "audit_events",
        ["tenant_id", "request_id"],
        unique=False,
    )
    op.create_index(
        "ix_audit_events_tenant_outcome",
        "audit_events",
        ["tenant_id", "outcome"],
        unique=False,
    )

    op.create_table(
        "request_lineage",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("request_id", sa.String(length=128), nullable=False),
        sa.Column("stage_name", sa.String(length=64), nullable=False),
        sa.Column("stage_order", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("policy_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("policy_version", sa.Integer(), nullable=True),
        sa.Column("safe_metadata", sa.JSON(), nullable=False),
        sa.Column("failure_category", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["organizations.id"],
            name=op.f("fk_request_lineage_tenant_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_request_lineage")),
    )
    op.create_index(
        "ix_request_lineage_tenant_req",
        "request_lineage",
        ["tenant_id", "request_id", "stage_order"],
        unique=False,
    )

    op.create_table(
        "provider_configurations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("provider_name", sa.String(length=64), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("approved", sa.Boolean(), nullable=False),
        sa.Column("supported_classifications", sa.JSON(), nullable=False),
        sa.Column("supports_vision", sa.Boolean(), nullable=False),
        sa.Column("retention_status", sa.String(length=64), nullable=False),
        sa.Column("retention_notes", sa.Text(), nullable=True),
        sa.Column("external_processing_acknowledged", sa.Boolean(), nullable=False),
        sa.Column("config_version", sa.Integer(), nullable=False),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_by", sa.String(length=200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["organizations.id"],
            name=op.f("fk_provider_configurations_tenant_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_provider_configurations")),
        sa.UniqueConstraint(
            "tenant_id",
            "provider_name",
            name="uq_provider_configs_tenant_provider",
        ),
    )
    op.create_index(
        "ix_provider_configs_tenant_enabled",
        "provider_configurations",
        ["tenant_id", "enabled"],
        unique=False,
    )

    op.create_table(
        "provider_verifications",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("provider_name", sa.String(length=64), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=64), nullable=False),
        sa.Column("latency_ms", sa.Float(), nullable=True),
        sa.Column("error_category", sa.String(length=128), nullable=True),
        sa.Column("verified_by", sa.String(length=200), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["organizations.id"],
            name=op.f("fk_provider_verifications_tenant_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_provider_verifications")),
    )
    op.create_index(
        "ix_provider_verifications_tenant_time",
        "provider_verifications",
        ["tenant_id", "verified_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_provider_verifications_tenant_time", table_name="provider_verifications")
    op.drop_table("provider_verifications")
    op.drop_index("ix_provider_configs_tenant_enabled", table_name="provider_configurations")
    op.drop_table("provider_configurations")
    op.drop_index("ix_request_lineage_tenant_req", table_name="request_lineage")
    op.drop_table("request_lineage")
    op.drop_index("ix_audit_events_tenant_outcome", table_name="audit_events")
    op.drop_index("ix_audit_events_tenant_request_id", table_name="audit_events")
    op.drop_index("ix_audit_events_tenant_created", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_index("ix_policy_versions_policy_ver", table_name="privacy_policy_versions")
    op.drop_table("privacy_policy_versions")
    op.drop_index("ix_privacy_policies_tenant_status", table_name="privacy_policies")
    op.drop_table("privacy_policies")
