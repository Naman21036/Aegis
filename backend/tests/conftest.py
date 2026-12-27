"""Shared pytest fixtures using isolated temporary SQLite async DB and fake Redis."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from pathlib import Path

TEST_SECRET_KEY = "test-secret-key-for-dpdp-shield-unit-tests-0123456789"
os.environ.setdefault("SECRET_KEY", TEST_SECRET_KEY)
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import event  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.core.encryption import generate_aes_256_key_b64  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.redis import RedisManager  # noqa: E402
from app.db.session import DatabaseManager  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Organization  # noqa: E402
from app.services.auth_service import create_api_key  # noqa: E402

TEST_VAULT_KEY_B64 = generate_aes_256_key_b64()
TEST_HMAC_KEY = "test-hmac-secret-key-for-dpdp-shield-phase3-0123456789"


class FakeRedisManager(RedisManager):
    """Lightweight Redis stub for isolated unit tests."""

    def __init__(self, *, healthy: bool = True) -> None:
        super().__init__(redis_url="redis://fake:6379/0", namespace="dpdp_test")
        self.healthy = healthy
        self.initialized = False
        self.closed = False

    def init(self) -> None:
        self.initialized = True

    async def close(self) -> None:
        self.closed = True

    async def check_health(self) -> bool:
        return self.healthy


def _enable_sqlite_foreign_keys(db_manager: DatabaseManager) -> None:
    @event.listens_for(db_manager.engine.sync_engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "test_dpdp_shield.db"
    return Settings(
        app_env="test",
        debug=False,
        log_level="WARNING",
        secret_key=TEST_SECRET_KEY,
        database_url=f"sqlite+aiosqlite:///{db_file.as_posix()}",
        redis_url="redis://fake:6379/0",
        cors_allowed_origins=["http://localhost:3000"],
        max_request_body_bytes=4096,
        default_session_ttl_seconds=3600,
        max_session_ttl_seconds=7200,
        enable_nlp_detection=False,
        vault_encryption_key=TEST_VAULT_KEY_B64,
        vault_encryption_key_version="v1",
        hmac_secret_key=TEST_HMAC_KEY,
        hmac_key_version="v1",
    )


@pytest.fixture
async def db_manager(test_settings: Settings) -> AsyncIterator[DatabaseManager]:
    manager = DatabaseManager(test_settings.database_url)
    manager.init()
    _enable_sqlite_foreign_keys(manager)
    async with manager.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield manager
    finally:
        await manager.dispose()


@pytest.fixture
def fake_redis() -> FakeRedisManager:
    return FakeRedisManager(healthy=True)


@pytest.fixture
async def client(
    test_settings: Settings,
    db_manager: DatabaseManager,
    fake_redis: FakeRedisManager,
) -> AsyncIterator[AsyncClient]:
    app = create_app(
        settings=test_settings,
        db_manager=db_manager,
        redis_manager=fake_redis,
    )
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac,
    ):
        yield ac


@pytest.fixture
async def db_session(db_manager: DatabaseManager) -> AsyncIterator[AsyncSession]:
    async with db_manager.session_factory() as session:
        yield session


@pytest.fixture
async def seeded_tenants(db_session: AsyncSession) -> dict[str, dict[str, object]]:
    """Seed two synthetic organizations with scoped API keys."""
    org_a = Organization(name="Tenant Alpha", slug="tenant-alpha")
    org_b = Organization(name="Tenant Beta", slug="tenant-beta")
    db_session.add_all([org_a, org_b])
    await db_session.flush()

    key_a, gen_a = await create_api_key(
        db_session,
        tenant_id=org_a.id,
        label="Alpha full key",
        scopes=[
            "sessions:write",
            "sessions:read",
            "sessions:delete",
            "pii:detect",
            "gateway:invoke",
            "policies:read",
            "policies:write",
            "audit:read",
            "providers:read",
            "providers:write",
            "erasure:read",
            "erasure:write",
            "rag:read",
            "rag:write",
            "rag:delete",
        ],
        secret_key=TEST_SECRET_KEY,
    )
    key_a_ro, gen_a_ro = await create_api_key(
        db_session,
        tenant_id=org_a.id,
        label="Alpha read-only key",
        scopes=["sessions:read"],
        secret_key=TEST_SECRET_KEY,
    )
    key_b, gen_b = await create_api_key(
        db_session,
        tenant_id=org_b.id,
        label="Beta full key",
        scopes=["sessions:write", "sessions:read", "sessions:delete"],
        secret_key=TEST_SECRET_KEY,
    )
    await db_session.commit()

    return {
        "a": {
            "org": org_a,
            "key_record": key_a,
            "raw_key": gen_a.raw_key,
            "readonly_key": gen_a_ro.raw_key,
            "readonly_record": key_a_ro,
        },
        "b": {
            "org": org_b,
            "key_record": key_b,
            "raw_key": gen_b.raw_key,
        },
    }
