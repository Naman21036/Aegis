"""Comprehensive Phase 6 tests: erasure state machine, discovery, adapters, holds, retry."""

from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.erasure.adapters.base import AdapterDeleteResult, AdapterVerifyResult, DiscoveredRecord
from app.erasure.adapters.postgres_adapter import PostgresErasureAdapter
from app.erasure.adapters.vault_adapter import TokenVaultErasureAdapter
from app.erasure.orchestrator import ErasureOrchestrator
from app.erasure.retention import release_legal_hold
from app.erasure.state_machine import transition_request_status
from app.erasure.workers import celery_app
from app.models import (
    ErasureRequest,
    ErasureStatus,
    LegalHold,
    SessionEntity,
    TokenVaultEntry,
    VerificationStatus,
)


async def test_full_session_erasure_workflow_and_no_pii_leakage(
    client: AsyncClient,
    db_session: AsyncSession,
    seeded_tenants: dict[str, dict[str, object]],
) -> None:
    key_a: str = seeded_tenants["a"]["raw_key"]  # type: ignore[assignment]
    key_b: str = seeded_tenants["b"]["raw_key"]  # type: ignore[assignment]
    headers_a = {"Authorization": f"Bearer {key_a}"}

    # Create session and tokenize synthetic PII into session_entities + token_vault
    sess_id = (
        await client.post("/v1/sessions", json={"user_id": "u-erase-1"}, headers=headers_a)
    ).json()["session_id"]

    tok = await client.post(
        f"/v1/sessions/{sess_id}/tokenize",
        json={"user_id": "u-erase-1", "text": "My name is Rahul Sharma and PAN is ABCPK1234F."},
        headers=headers_a,
    )
    assert tok.status_code == 200

    # Submit & synchronously execute erasure
    resp = await client.post(
        "/v1/erasure",
        json={
            "subject_ref": "u-erase-1",
            "scope_type": "session",
            "session_id": sess_id,
            "execute_synchronously": True,
        },
        headers=headers_a,
    )
    assert resp.status_code == 202
    body = resp.json()
    req_id = body["id"]
    assert body["status"] == ErasureStatus.COMPLETED.value
    assert body["verification_status"] == VerificationStatus.DELETED_AND_VERIFIED.value
    assert "does not guarantee deletion from external" in body["third_party_notice"].lower()

    # Manifest must contain ZERO raw PII
    manifest_resp = await client.get(f"/v1/erasure/{req_id}/manifest", headers=headers_a)
    assert manifest_resp.status_code == 200
    assert len(manifest_resp.json()) >= 2
    assert "Rahul Sharma" not in manifest_resp.text
    assert "ABCPK1234F" not in manifest_resp.text

    # Tasks completed
    tasks_resp = await client.get(f"/v1/erasure/{req_id}/tasks", headers=headers_a)
    assert tasks_resp.status_code == 200
    assert all(t["status"] == "COMPLETED" for t in tasks_resp.json())

    # Verify vault & registry records are gone from PostgreSQL
    sid_uuid = uuid.UUID(sess_id)
    assert (
        await db_session.execute(
            select(TokenVaultEntry).where(TokenVaultEntry.session_id == sid_uuid)
        )
    ).scalars().all() == []
    assert (
        await db_session.execute(select(SessionEntity).where(SessionEntity.session_id == sid_uuid))
    ).scalars().all() == []

    # Idempotent re-submission returns existing request
    dup = await client.post(
        "/v1/erasure",
        json={"subject_ref": "u-erase-1", "scope_type": "session", "session_id": sess_id},
        headers=headers_a,
    )
    assert dup.status_code == 202
    assert dup.json()["id"] == req_id

    # Cross-tenant cannot access Tenant A's erasure request
    cross = await client.get(
        f"/v1/erasure/{req_id}",
        headers={"Authorization": f"Bearer {key_b}"},
    )
    assert cross.status_code in (403, 404)


async def test_legal_hold_blocks_and_release_allows_erasure(
    db_session: AsyncSession,
    seeded_tenants: dict[str, dict[str, object]],
) -> None:
    org_id: uuid.UUID = seeded_tenants["a"]["org"].id  # type: ignore[attr-defined]
    hold = LegalHold(
        tenant_id=org_id,
        subject_ref="u-held",
        reason_category="regulatory_investigation",
        active=True,
        created_by="compliance-officer",
    )
    db_session.add(hold)
    await db_session.commit()

    orchestrator = ErasureOrchestrator(
        adapters=[TokenVaultErasureAdapter(), PostgresErasureAdapter()]
    )
    req, _ = await orchestrator.submit_request(
        db_session,
        tenant_id=org_id,
        requesting_actor="admin",
        subject_ref="u-held",
        scope_type="subject",
        idempotency_key="hold-test-1",
    )
    assert req.status == ErasureStatus.BLOCKED_BY_RETENTION.value
    assert req.verification_status == VerificationStatus.BLOCKED_BY_RETENTION.value

    await release_legal_hold(db_session, tenant_id=org_id, hold_id=hold.id, actor="legal-counsel")
    req2, _ = await orchestrator.submit_request(
        db_session,
        tenant_id=org_id,
        requesting_actor="admin",
        subject_ref="u-held",
        scope_type="subject",
        idempotency_key="hold-test-2",
    )
    assert req2.status == ErasureStatus.QUEUED.value


async def test_partial_failure_never_marked_completed_and_retry_recovers(
    db_session: AsyncSession,
    seeded_tenants: dict[str, dict[str, object]],
) -> None:
    org_id: uuid.UUID = seeded_tenants["a"]["org"].id  # type: ignore[attr-defined]

    class FlakyAdapter:
        backend_name = "flaky_store"

        def __init__(self) -> None:
            self.should_fail = True

        async def discover(self, db, *, tenant_id, subject_ref, target_session_id):  # type: ignore[no-untyped-def]
            return [
                DiscoveredRecord(
                    backend=self.backend_name,
                    record_category="test_rec",
                    opaque_record_ref="flaky:1",
                    session_ref=None,
                    deletion_strategy="del",
                    verification_strategy="verify",
                )
            ]

        async def delete(self, db, *, tenant_id, target_refs):  # type: ignore[no-untyped-def]
            if self.should_fail:
                return AdapterDeleteResult(
                    success=False, error_code="transient_err", retryable=True
                )
            return AdapterDeleteResult(success=True, deleted_count=len(target_refs))

        async def verify(self, db, *, tenant_id, target_refs):  # type: ignore[no-untyped-def]
            return AdapterVerifyResult(
                status=VerificationStatus.DELETED_AND_VERIFIED,
                verification_method="mock_verify",
            )

    flaky = FlakyAdapter()
    orchestrator = ErasureOrchestrator(adapters=[PostgresErasureAdapter(), flaky])
    req, _ = await orchestrator.submit_request(
        db_session,
        tenant_id=org_id,
        requesting_actor="admin",
        subject_ref="u-partial",
        scope_type="subject",
        idempotency_key="partial-test-1",
    )
    req = await orchestrator.execute_request(db_session, tenant_id=org_id, request_id=req.id)
    assert req.status == ErasureStatus.PARTIALLY_COMPLETED.value
    assert req.status != ErasureStatus.COMPLETED.value

    # Recover backend and retry -> transitions cleanly to COMPLETED
    flaky.should_fail = False
    req = await orchestrator.retry_request(
        db_session, tenant_id=org_id, request_id=req.id, actor="operator"
    )
    assert req.status == ErasureStatus.COMPLETED.value
    assert req.verification_status == VerificationStatus.DELETED_AND_VERIFIED.value


async def test_invalid_state_transition_rejected(
    db_session: AsyncSession,
    seeded_tenants: dict[str, dict[str, object]],
) -> None:
    org_id: uuid.UUID = seeded_tenants["a"]["org"].id  # type: ignore[attr-defined]
    req = ErasureRequest(
        tenant_id=org_id,
        idempotency_key="bad-trans-1",
        requesting_actor="admin",
        subject_ref="u-x",
        scope_type="subject",
        status=ErasureStatus.REQUESTED.value,
    )
    db_session.add(req)
    await db_session.flush()

    with pytest.raises(ConflictError):
        await transition_request_status(db_session, req, ErasureStatus.COMPLETED, actor="admin")

    with pytest.raises(NotFoundError):
        orchestrator = ErasureOrchestrator(adapters=[PostgresErasureAdapter()])
        await orchestrator.execute_request(
            db_session, tenant_id=uuid.uuid4(), request_id=req.id
        )


def test_celery_erasure_task_registered() -> None:
    assert "dpdp.erasure.execute_request" in celery_app.tasks
