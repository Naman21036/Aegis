"""Phase 3 schema: session_entities and token_vault.

Revision ID: 0002_phase3_session_vault
Revises: 0001_phase1_foundation
Create Date: 2026-12-28
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_phase3_session_vault"
down_revision: str | Sequence[str] | None = "0001_phase1_foundation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "session_entities",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("session_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("token", sa.String(length=64), nullable=False),
        sa.Column("entity_fingerprint", sa.LargeBinary(length=32), nullable=False),
        sa.Column("hmac_key_version", sa.String(length=64), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("occurrence_count", sa.Integer(), nullable=False),
        sa.Column("relationships", sa.JSON(), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "session_id"],
            ["privacy_sessions.tenant_id", "privacy_sessions.id"],
            name="fk_session_entities_tenant_session_privacy_sessions",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_session_entities")),
        sa.UniqueConstraint("tenant_id", "session_id", "id", name="uq_session_entities_scope_id"),
        sa.UniqueConstraint(
            "tenant_id",
            "session_id",
            "entity_type",
            "entity_fingerprint",
            "hmac_key_version",
            name="uq_session_entities_scoped_fingerprint",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "session_id",
            "token",
            name="uq_session_entities_session_token",
        ),
    )

    op.create_table(
        "token_vault",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("tenant_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("session_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("session_entity_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("token", sa.String(length=64), nullable=False),
        sa.Column("ciphertext", sa.LargeBinary(), nullable=True),
        sa.Column("nonce", sa.LargeBinary(length=12), nullable=True),
        sa.Column("encryption_key_version", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("erased_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "session_id", "session_entity_id"],
            [
                "session_entities.tenant_id",
                "session_entities.session_id",
                "session_entities.id",
            ],
            name="fk_token_vault_scope_session_entities",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_token_vault")),
        sa.UniqueConstraint(
            "tenant_id",
            "session_id",
            "session_entity_id",
            name="uq_token_vault_scope_entity",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "session_id",
            "token",
            name="uq_token_vault_scope_token",
        ),
    )
    op.create_index(
        "ix_token_vault_status_expires_at",
        "token_vault",
        ["status", "expires_at"],
        unique=False,
    )
    op.create_index(
        "ix_token_vault_key_version_status",
        "token_vault",
        ["encryption_key_version", "status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_token_vault_key_version_status", table_name="token_vault")
    op.drop_index("ix_token_vault_status_expires_at", table_name="token_vault")
    op.drop_table("token_vault")
    op.drop_table("session_entities")
