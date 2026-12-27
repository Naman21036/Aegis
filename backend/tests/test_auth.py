"""Authentication, revocation, expiry, and scope enforcement tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password, verify_password
from app.models import ApiKey, Organization
from app.services.auth_service import create_api_key, revoke_api_key
from tests.conftest import TEST_SECRET_KEY


async def test_missing_credentials_rejected(client: AsyncClient) -> None:
    resp = await client.post("/v1/sessions", json={"user_id": "usr_1"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"


async def test_malformed_and_invalid_credentials_rejected(client: AsyncClient) -> None:
    resp_bad_scheme = await client.post(
        "/v1/sessions",
        json={"user_id": "usr_1"},
        headers={"Authorization": "Basic abcdef"},
    )
    assert resp_bad_scheme.status_code == 401

    resp_bad_key = await client.post(
        "/v1/sessions",
        json={"user_id": "usr_1"},
        headers={"Authorization": "Bearer dpdp_not_a_real_key_1234567890"},
    )
    assert resp_bad_key.status_code == 401


async def test_revoked_credential_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
    seeded_tenants: dict[str, dict[str, object]],
) -> None:
    org_a: Organization = seeded_tenants["a"]["org"]  # type: ignore[assignment]
    key_record: ApiKey = seeded_tenants["a"]["key_record"]  # type: ignore[assignment]
    raw_key: str = seeded_tenants["a"]["raw_key"]  # type: ignore[assignment]

    # Raw key must never be persisted verbatim
    assert key_record.key_hash != raw_key
    assert raw_key not in key_record.key_hash

    await revoke_api_key(db_session, tenant_id=org_a.id, api_key_id=key_record.id)
    await db_session.commit()

    resp = await client.post(
        "/v1/sessions",
        json={"user_id": "usr_1"},
        headers={"Authorization": f"Bearer {raw_key}"},
    )
    assert resp.status_code == 401


async def test_expired_credential_rejected(
    client: AsyncClient,
    db_session: AsyncSession,
    seeded_tenants: dict[str, dict[str, object]],
) -> None:
    org_a: Organization = seeded_tenants["a"]["org"]  # type: ignore[assignment]
    _, gen_expired = await create_api_key(
        db_session,
        tenant_id=org_a.id,
        label="Expired key",
        scopes=["sessions:write"],
        secret_key=TEST_SECRET_KEY,
        expires_at=datetime.now(UTC) - timedelta(minutes=5),
    )
    await db_session.commit()

    resp = await client.post(
        "/v1/sessions",
        json={"user_id": "usr_1"},
        headers={"Authorization": f"Bearer {gen_expired.raw_key}"},
    )
    assert resp.status_code == 401


async def test_scope_enforcement_rejects_readonly_key_for_write(
    client: AsyncClient,
    seeded_tenants: dict[str, dict[str, object]],
) -> None:
    readonly_key: str = seeded_tenants["a"]["readonly_key"]  # type: ignore[assignment]
    resp = await client.post(
        "/v1/sessions",
        json={"user_id": "usr_1"},
        headers={"Authorization": f"Bearer {readonly_key}"},
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "forbidden"


def test_argon2id_password_hashing_roundtrip() -> None:
    hashed = hash_password("synthetic-operator-pass")
    assert hashed != "synthetic-operator-pass"
    assert verify_password("synthetic-operator-pass", hashed) is True
    assert verify_password("wrong-pass", hashed) is False
