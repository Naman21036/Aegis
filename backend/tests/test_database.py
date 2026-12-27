"""Database migration, constraint, and transaction rollback tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import DatabaseManager
from app.models import Organization, PrivacySession, User


def test_alembic_upgrade_and_downgrade(tmp_path: Path) -> None:
    db_file = tmp_path / "alembic_test.db"
    backend_dir = Path(__file__).resolve().parent.parent
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{db_file.as_posix()}")

    command.upgrade(alembic_cfg, "head")
    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")


async def test_composite_fk_prevents_cross_tenant_session_user(
    db_session: AsyncSession,
) -> None:
    org_a = Organization(name="Org A", slug="org-a-fk")
    org_b = Organization(name="Org B", slug="org-b-fk")
    db_session.add_all([org_a, org_b])
    await db_session.flush()

    user_a = User(tenant_id=org_a.id, external_user_ref="usr-a")
    db_session.add(user_a)
    await db_session.flush()

    now = datetime.now(UTC)
    invalid_session = PrivacySession(
        tenant_id=org_b.id,
        user_id=user_a.id,
        created_at=now,
        expires_at=now + timedelta(hours=1),
    )
    db_session.add(invalid_session)
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


async def test_session_expiry_check_constraint(db_session: AsyncSession) -> None:
    org = Organization(name="Org Check", slug="org-check")
    db_session.add(org)
    await db_session.flush()

    user = User(tenant_id=org.id, external_user_ref="usr-chk")
    db_session.add(user)
    await db_session.flush()

    now = datetime.now(UTC)
    bad = PrivacySession(
        tenant_id=org.id,
        user_id=user.id,
        created_at=now,
        expires_at=now - timedelta(minutes=1),
    )
    db_session.add(bad)
    with pytest.raises(IntegrityError):
        await db_session.flush()
    await db_session.rollback()


async def test_transaction_rollback_discards_uncommitted_data(
    db_manager: DatabaseManager,
) -> None:
    async with db_manager.session_factory() as session:
        session.add(Organization(name="Rollback Org", slug="rollback-org"))
        await session.flush()
        await session.rollback()

    async with db_manager.session_factory() as session:
        found = (
            await session.execute(select(Organization).where(Organization.slug == "rollback-org"))
        ).scalar_one_or_none()
        assert found is None


async def test_phase1_to_phase7_tables_created(db_manager: DatabaseManager) -> None:
    async with db_manager.engine.connect() as conn:
        tables = await conn.run_sync(lambda sync_conn: set(inspect(sync_conn).get_table_names()))
    assert tables == {
        "organizations",
        "api_keys",
        "users",
        "privacy_sessions",
        "session_entities",
        "token_vault",
        "privacy_policies",
        "privacy_policy_versions",
        "audit_events",
        "request_lineage",
        "provider_configurations",
        "provider_verifications",
        "erasure_requests",
        "erasure_state_transitions",
        "erasure_manifests",
        "erasure_tasks",
        "erasure_verifications",
        "retention_policies",
        "legal_holds",
        "rag_documents",
        "rag_document_versions",
        "rag_document_chunks",
        "rag_document_entities",
        "rag_access_permissions",
        "rag_processing_jobs",
        "rag_embedding_metadata",
    }
