"""Session lifecycle and tenant/user isolation tests."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PrivacySession, SessionStatus


async def test_session_create_get_close_lifecycle(
    client: AsyncClient,
    seeded_tenants: dict[str, dict[str, object]],
) -> None:
    raw_key_a: str = seeded_tenants["a"]["raw_key"]  # type: ignore[assignment]
    headers = {"Authorization": f"Bearer {raw_key_a}"}

    create_resp = await client.post(
        "/v1/sessions",
        json={"user_id": "synthetic-user-01", "external_session_ref": "chat-1"},
        headers=headers,
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    session_id = created["session_id"]
    assert created["status"] == "active"
    assert created["user_id"] == "synthetic-user-01"
    assert created["external_session_ref"] == "chat-1"

    get_resp = await client.get(
        f"/v1/sessions/{session_id}",
        params={"user_id": "synthetic-user-01"},
        headers=headers,
    )
    assert get_resp.status_code == 200
    assert get_resp.json()["session_id"] == session_id

    close_resp = await client.delete(
        f"/v1/sessions/{session_id}",
        params={"user_id": "synthetic-user-01"},
        headers=headers,
    )
    assert close_resp.status_code == 200
    assert close_resp.json()["status"] == "closed"
    assert close_resp.json()["closed_at"] is not None

    # Idempotent close
    close_again = await client.delete(f"/v1/sessions/{session_id}", headers=headers)
    assert close_again.status_code == 200
    assert close_again.json()["status"] == "closed"


async def test_cross_tenant_session_access_rejected(
    client: AsyncClient,
    seeded_tenants: dict[str, dict[str, object]],
) -> None:
    key_a: str = seeded_tenants["a"]["raw_key"]  # type: ignore[assignment]
    key_b: str = seeded_tenants["b"]["raw_key"]  # type: ignore[assignment]

    create_resp = await client.post(
        "/v1/sessions",
        json={"user_id": "synthetic-user-a"},
        headers={"Authorization": f"Bearer {key_a}"},
    )
    assert create_resp.status_code == 201
    session_id = create_resp.json()["session_id"]

    # Tenant B tries to read Tenant A's session
    get_resp = await client.get(
        f"/v1/sessions/{session_id}",
        headers={"Authorization": f"Bearer {key_b}"},
    )
    assert get_resp.status_code == 404
    assert get_resp.json()["error"]["code"] == "not_found"

    # Tenant B tries to close Tenant A's session
    del_resp = await client.delete(
        f"/v1/sessions/{session_id}",
        headers={"Authorization": f"Bearer {key_b}"},
    )
    assert del_resp.status_code == 404


async def test_cross_user_session_access_rejected(
    client: AsyncClient,
    seeded_tenants: dict[str, dict[str, object]],
) -> None:
    key_a: str = seeded_tenants["a"]["raw_key"]  # type: ignore[assignment]
    headers = {"Authorization": f"Bearer {key_a}"}

    create_resp = await client.post(
        "/v1/sessions",
        json={"user_id": "synthetic-user-1"},
        headers=headers,
    )
    session_id = create_resp.json()["session_id"]

    get_resp = await client.get(
        f"/v1/sessions/{session_id}",
        params={"user_id": "synthetic-user-2"},
        headers=headers,
    )
    assert get_resp.status_code == 404

    del_resp = await client.delete(
        f"/v1/sessions/{session_id}",
        params={"user_id": "synthetic-user-2"},
        headers=headers,
    )
    assert del_resp.status_code == 404


async def test_expired_session_transitions_to_expired(
    client: AsyncClient,
    db_session: AsyncSession,
    seeded_tenants: dict[str, dict[str, object]],
) -> None:
    key_a: str = seeded_tenants["a"]["raw_key"]  # type: ignore[assignment]
    headers = {"Authorization": f"Bearer {key_a}"}

    create_resp = await client.post(
        "/v1/sessions",
        json={"user_id": "synthetic-user-exp"},
        headers=headers,
    )
    session_id = uuid.UUID(create_resp.json()["session_id"])

    row = (
        await db_session.execute(select(PrivacySession).where(PrivacySession.id == session_id))
    ).scalar_one()
    row.created_at = datetime.now(UTC) - timedelta(hours=2)
    row.expires_at = datetime.now(UTC) - timedelta(hours=1)
    await db_session.commit()

    get_resp = await client.get(f"/v1/sessions/{session_id}", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["status"] == SessionStatus.EXPIRED.value


async def test_client_supplied_tenant_id_rejected(
    client: AsyncClient,
    seeded_tenants: dict[str, dict[str, object]],
) -> None:
    key_a: str = seeded_tenants["a"]["raw_key"]  # type: ignore[assignment]
    resp = await client.post(
        "/v1/sessions",
        json={"user_id": "usr_1", "tenant_id": str(uuid.uuid4())},
        headers={"Authorization": f"Bearer {key_a}"},
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "validation_error"
