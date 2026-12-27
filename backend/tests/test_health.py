"""Application health, lifecycle, middleware, and error-handling tests."""

from __future__ import annotations

from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.db.session import DatabaseManager
from app.main import create_app
from tests.conftest import FakeRedisManager


class UnhealthyDatabaseManager(DatabaseManager):
    def __init__(self) -> None:
        super().__init__("sqlite+aiosqlite:///:memory:")

    async def check_health(self) -> bool:
        return False


async def test_health_ok_and_correlation_id(client: AsyncClient) -> None:
    resp = await client.get("/v1/health", headers={"X-Request-ID": "req-test-123"})
    assert resp.status_code == 200
    assert resp.headers["X-Request-ID"] == "req-test-123"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    body = resp.json()
    assert body["status"] == "ok"
    assert body["application"] == "ok"
    assert body["dependencies"]["database"] == "ok"
    assert body["dependencies"]["redis"] == "ok"


async def test_health_database_unavailable(test_settings: Settings) -> None:
    fake_redis = FakeRedisManager(healthy=True)
    app = create_app(
        settings=test_settings,
        db_manager=UnhealthyDatabaseManager(),
        redis_manager=fake_redis,
    )
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac,
    ):
        resp = await ac.get("/v1/health")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["application"] == "ok"
    assert body["dependencies"]["database"] == "unavailable"
    assert body["dependencies"]["redis"] == "ok"


async def test_health_redis_unavailable(
    test_settings: Settings,
    db_manager: DatabaseManager,
) -> None:
    fake_redis = FakeRedisManager(healthy=False)
    app = create_app(
        settings=test_settings,
        db_manager=db_manager,
        redis_manager=fake_redis,
    )
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac,
    ):
        resp = await ac.get("/v1/health")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["application"] == "ok"
    assert body["dependencies"]["database"] == "ok"
    assert body["dependencies"]["redis"] == "unavailable"


async def test_lifespan_initializes_and_closes_redis(
    test_settings: Settings,
    db_manager: DatabaseManager,
) -> None:
    fake_redis = FakeRedisManager(healthy=True)
    app = create_app(
        settings=test_settings,
        db_manager=db_manager,
        redis_manager=fake_redis,
    )
    async with app.router.lifespan_context(app):
        assert fake_redis.initialized is True
        assert fake_redis.closed is False
    assert fake_redis.closed is True


async def test_payload_size_limit_rejected(client: AsyncClient) -> None:
    oversized = "x" * 5000
    resp = await client.post(
        "/v1/sessions",
        content=f'{{"user_id": "{oversized}"}}',
        headers={"Content-Type": "application/json"},
    )
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "payload_too_large"


async def test_unhandled_exception_does_not_leak_internals(
    test_settings: Settings,
    db_manager: DatabaseManager,
    fake_redis: FakeRedisManager,
) -> None:
    app = create_app(
        settings=test_settings,
        db_manager=db_manager,
        redis_manager=fake_redis,
    )

    @app.get("/v1/boom")
    async def boom() -> None:
        raise RuntimeError("sensitive internal detail")

    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://test",
    ) as ac:
        resp = await ac.get("/v1/boom")

    assert resp.status_code == 500
    assert "sensitive internal detail" not in resp.text
    assert resp.json()["error"]["code"] == "internal_error"


def test_comma_separated_cors_env_var(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("SECRET_KEY", "x" * 40)
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "http://localhost:3000,https://admin.example.local")
    s = Settings()
    assert s.cors_allowed_origins == ["http://localhost:3000", "https://admin.example.local"]
