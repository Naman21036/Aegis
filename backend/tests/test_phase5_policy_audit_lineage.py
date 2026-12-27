"""Phase 5 tests: deterministic policy engine, audit system, lineage, and metrics."""

from __future__ import annotations

import uuid

from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.db.session import DatabaseManager
from app.main import create_app
from app.models.policy import PolicyAction
from app.privacy.policy_engine import (
    PolicyEvaluationContext,
    PolicySnapshot,
    evaluate_entity_policy,
)
from tests.conftest import FakeRedisManager
from tests.test_gateway import RecordingProviderAdapter


def test_deterministic_policy_priority_and_tiebreak() -> None:
    snap = PolicySnapshot(
        policy_id=uuid.uuid4(),
        version=1,
        name="conflict-test",
        default_action=PolicyAction.TOKENIZE,
        rules=[
            {"entity_type": "PAN", "action": "ALLOW", "priority": 10},
            {"entity_type": "PAN", "action": "BLOCK", "priority": 10},
            {"entity_type": "EMAIL", "action": "MASK", "priority": 5, "provider": "mistral"},
            {"entity_type": "EMAIL", "action": "REDACT", "priority": 20, "min_confidence": 0.99},
        ],
    )
    ctx = PolicyEvaluationContext(tenant_id=uuid.uuid4(), provider="mistral")

    # Tie at priority=10 breaks to most restrictive: BLOCK > ALLOW
    dec_pan = evaluate_entity_policy(
        snap, entity_type="PAN", confidence=0.95, detection_source="pan_regex", context=ctx
    )
    assert dec_pan.action == PolicyAction.BLOCK

    # High-priority EMAIL rule requires conf>=0.99 so falls back to MASK rule
    dec_email = evaluate_entity_policy(
        snap, entity_type="EMAIL", confidence=0.95, detection_source="email_regex", context=ctx
    )
    assert dec_email.action == PolicyAction.MASK


async def test_policy_crud_versioning_isolation_and_gateway_enforcement(
    test_settings: Settings,
    db_manager: DatabaseManager,
    fake_redis: FakeRedisManager,
    seeded_tenants: dict[str, dict[str, object]],
) -> None:
    key_a: str = seeded_tenants["a"]["raw_key"]  # type: ignore[assignment]
    key_b: str = seeded_tenants["b"]["raw_key"]  # type: ignore[assignment]
    headers_a = {"Authorization": f"Bearer {key_a}"}
    provider = RecordingProviderAdapter(reply_text="All set.")
    app = create_app(
        settings=test_settings,
        db_manager=db_manager,
        redis_manager=fake_redis,
        provider_adapter=provider,
    )

    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac,
    ):
        # Create policy blocking PAN and masking EMAIL
        create_resp = await ac.post(
            "/v1/policies",
            json={
                "name": "strict-pan-policy",
                "default_action": "TOKENIZE",
                "rules": [
                    {"entity_type": "PAN", "action": "BLOCK", "priority": 100},
                    {"entity_type": "EMAIL", "action": "MASK", "priority": 80},
                ],
            },
            headers=headers_a,
        )
        assert create_resp.status_code == 201
        policy = create_resp.json()
        policy_id = policy["id"]
        assert policy["current_version"] == 1

        # Tenant B cannot read Tenant A's policy
        cross = await ac.get(
            f"/v1/policies/{policy_id}",
            headers={"Authorization": f"Bearer {key_b}"},
        )
        assert cross.status_code in (403, 404)

        # Create session and invoke gateway with PAN -> BLOCKED (provider NOT called!)
        sess = (
            await ac.post("/v1/sessions", json={"user_id": "u-pol"}, headers=headers_a)
        ).json()["session_id"]

        blocked_resp = await ac.post(
            "/v1/chat/completions",
            json={
                "session_id": sess,
                "user_id": "u-pol",
                "policy_id": policy_id,
                "messages": [{"role": "user", "content": "My PAN is ABCPK1234F."}],
            },
            headers={**headers_a, "X-Request-ID": "req-blocked-01"},
        )
        assert blocked_resp.status_code == 422
        assert blocked_resp.json()["error"]["code"] == "policy_blocked"
        assert len(provider.requests) == 0

        # Check lineage & audit captured the blocked request with zero raw PII
        trace_resp = await ac.get("/v1/audit/requests/req-blocked-01", headers=headers_a)
        assert trace_resp.status_code == 200
        assert "ABCPK1234F" not in trace_resp.text
        trace = trace_resp.json()
        assert trace["audit_events"][0]["outcome"] == "blocked"
        assert trace["audit_events"][0]["policy_version"] == 1
        assert len(trace["lineage_stages"]) >= 3

        # Update policy to version 2 (MASK EMAIL, REDACT PAN) and verify version history
        patch_resp = await ac.patch(
            f"/v1/policies/{policy_id}",
            json={
                "rules": [
                    {"entity_type": "PAN", "action": "REDACT", "priority": 100},
                    {"entity_type": "EMAIL", "action": "MASK", "priority": 80},
                ]
            },
            headers=headers_a,
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["current_version"] == 2

        vers = await ac.get(f"/v1/policies/{policy_id}/versions", headers=headers_a)
        assert vers.status_code == 200
        assert [v["version"] for v in vers.json()] == [2, 1]

        # Gateway now enforces v2: REDACT PAN + MASK EMAIL
        ok_resp = await ac.post(
            "/v1/chat/completions",
            json={
                "session_id": sess,
                "user_id": "u-pol",
                "policy_id": policy_id,
                "messages": [
                    {"role": "user", "content": "PAN ABCPK1234F, email user@example.com."}
                ],
            },
            headers={**headers_a, "X-Request-ID": "req-ok-02"},
        )
        assert ok_resp.status_code == 200
        outbound_text = provider.requests[0].messages[0].content
        assert "[REDACTED]" in outbound_text
        assert "[EMAIL]" in outbound_text
        assert "ABCPK1234F" not in outbound_text
        assert "user@example.com" not in outbound_text

        # Audit query & filter
        audit_list = await ac.get(
            "/v1/audit/events",
            params={"outcome": "sanitized", "action": "REDACT"},
            headers=headers_a,
        )
        assert audit_list.status_code == 200
        assert len(audit_list.json()) >= 1
        assert "ABCPK1234F" not in audit_list.text

        # Deactivate policy -> gateway rejects explicitly referencing it
        deact = await ac.post(f"/v1/policies/{policy_id}/deactivate", headers=headers_a)
        assert deact.status_code == 200
        assert deact.json()["status"] == "inactive"

        inactive_call = await ac.post(
            "/v1/chat/completions",
            json={
                "session_id": sess,
                "user_id": "u-pol",
                "policy_id": policy_id,
                "messages": [{"role": "user", "content": "hello"}],
            },
            headers=headers_a,
        )
        assert inactive_call.status_code == 409

        # Prometheus metrics endpoint works with low-cardinality labels
        metrics_resp = await ac.get("/v1/metrics")
        assert metrics_resp.status_code == 200
        assert "dpdp_gateway_requests_total" in metrics_resp.text
        assert "req-ok-02" not in metrics_resp.text
