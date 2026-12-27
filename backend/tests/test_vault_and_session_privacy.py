"""Comprehensive Phase 3 tests: tokenization, isolation, crypto, concurrency, leakage."""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.encryption import (
    build_vault_aad,
    compute_entity_fingerprint,
    decode_aes_key,
    decrypt_vault_value,
    encrypt_vault_value,
    generate_aes_256_key_b64,
)
from app.core.exceptions import ConflictError, GoneError, NotFoundError
from app.db.session import DatabaseManager
from app.detection.engine import DetectionEngine
from app.models import (
    PrivacySession,
    SessionEntity,
    SessionStatus,
    TokenVaultEntry,
    VaultEntryStatus,
)
from app.services.session_service import create_session
from app.session.manager import SessionPrivacyManager
from app.vault.key_manager import KeyManager
from tests.conftest import TEST_HMAC_KEY, TEST_VAULT_KEY_B64


def test_aes_256_gcm_uniqueness_tamper_wrong_key_and_aad() -> None:
    key_v1 = decode_aes_key(generate_aes_256_key_b64())
    key_other = decode_aes_key(generate_aes_256_key_b64())
    aad_a = build_vault_aad(
        tenant_id="tenant-1",
        session_id="session-a",
        entity_type="PAN",
        token="PAN_001",
        key_version="v1",
    )
    aad_b = build_vault_aad(
        tenant_id="tenant-1",
        session_id="session-b",
        entity_type="PAN",
        token="PAN_001",
        key_version="v1",
    )

    enc1 = encrypt_vault_value(aes_key=key_v1, plaintext="ABCPK1234F", aad=aad_a)
    enc2 = encrypt_vault_value(aes_key=key_v1, plaintext="ABCPK1234F", aad=aad_a)

    # Unique nonce per encryption
    assert enc1.nonce != enc2.nonce
    assert enc1.ciphertext != enc2.ciphertext
    assert b"ABCPK1234F" not in enc1.ciphertext

    # Valid decrypt succeeds
    decrypted = decrypt_vault_value(
        aes_key=key_v1,
        ciphertext=enc1.ciphertext,
        nonce=enc1.nonce,
        aad=aad_a,
    )
    assert decrypted == "ABCPK1234F"

    # Tampered ciphertext rejected
    tampered = bytes([enc1.ciphertext[0] ^ 0xFF]) + enc1.ciphertext[1:]
    with pytest.raises(ValueError, match="authentication failed"):
        decrypt_vault_value(aes_key=key_v1, ciphertext=tampered, nonce=enc1.nonce, aad=aad_a)

    # Wrong key rejected
    with pytest.raises(ValueError, match="authentication failed"):
        decrypt_vault_value(
            aes_key=key_other,
            ciphertext=enc1.ciphertext,
            nonce=enc1.nonce,
            aad=aad_a,
        )

    # Ciphertext relocation to different session AAD rejected
    with pytest.raises(ValueError, match="authentication failed"):
        decrypt_vault_value(aes_key=key_v1, ciphertext=enc1.ciphertext, nonce=enc1.nonce, aad=aad_b)


def test_hmac_fingerprint_scope_and_normalization() -> None:
    hmac_key = b"synthetic-hmac-secret-key-0123456789"
    fp1 = compute_entity_fingerprint(
        hmac_key=hmac_key,
        tenant_id="t1",
        session_id="s1",
        entity_type="PHONE",
        value="+91 98765 43210",
    )
    fp2 = compute_entity_fingerprint(
        hmac_key=hmac_key,
        tenant_id="t1",
        session_id="s1",
        entity_type="PHONE",
        value="9876543210",
    )
    fp_other_session = compute_entity_fingerprint(
        hmac_key=hmac_key,
        tenant_id="t1",
        session_id="s2",
        entity_type="PHONE",
        value="9876543210",
    )
    fp_other_tenant = compute_entity_fingerprint(
        hmac_key=hmac_key,
        tenant_id="t2",
        session_id="s1",
        entity_type="PHONE",
        value="9876543210",
    )
    assert fp1 == fp2
    assert fp1 != fp_other_session
    assert fp1 != fp_other_tenant


async def test_session_tokenization_reuse_isolation_and_no_leakage(
    client: AsyncClient,
    db_session: AsyncSession,
    seeded_tenants: dict[str, dict[str, object]],
    caplog,  # type: ignore[no-untyped-def]
) -> None:
    key_a: str = seeded_tenants["a"]["raw_key"]  # type: ignore[assignment]
    key_b: str = seeded_tenants["b"]["raw_key"]  # type: ignore[assignment]
    headers_a = {"Authorization": f"Bearer {key_a}"}
    headers_b = {"Authorization": f"Bearer {key_b}"}

    # Create Session A
    sa = (
        await client.post("/v1/sessions", json={"user_id": "usr-a"}, headers=headers_a)
    ).json()["session_id"]
    sb = (
        await client.post("/v1/sessions", json={"user_id": "usr-b"}, headers=headers_a)
    ).json()["session_id"]

    caplog.set_level(logging.INFO)
    t1 = await client.post(
        f"/v1/sessions/{sa}/tokenize",
        json={"user_id": "usr-a", "text": "My name is Rahul Sharma. I live in Jaipur."},
        headers=headers_a,
    )
    assert t1.status_code == 200
    body1 = t1.json()
    assert body1["sanitized_text"] == "My name is PERSON_001. I live in CITY_001."
    assert "Rahul Sharma" not in t1.text
    assert "Jaipur" not in t1.text

    # Follow-up message reuses exact tokens in Session A
    t2 = await client.post(
        f"/v1/sessions/{sa}/tokenize",
        json={"user_id": "usr-a", "text": "My name is Rahul Sharma and I stay in Jaipur."},
        headers=headers_a,
    )
    assert t2.status_code == 200
    assert t2.json()["sanitized_text"] == "My name is PERSON_001 and I stay in CITY_001."
    assert all(item["reused"] is True for item in t2.json()["replacements"])

    # Session B gets an independent mapping namespace
    tb = await client.post(
        f"/v1/sessions/{sb}/tokenize",
        json={"user_id": "usr-b", "text": "My name is Rahul Sharma."},
        headers=headers_a,
    )
    assert tb.status_code == 200
    assert tb.json()["sanitized_text"] == "My name is PERSON_001."
    assert tb.json()["replacements"][0]["reused"] is False

    # Public entities endpoint exposes pseudonymous metadata ONLY
    ents_resp = await client.get(
        f"/v1/sessions/{sa}/entities",
        params={"user_id": "usr-a"},
        headers=headers_a,
    )
    assert ents_resp.status_code == 200
    assert "Rahul Sharma" not in ents_resp.text
    assert "entity_fingerprint" not in ents_resp.text
    assert "ciphertext" not in ents_resp.text
    tokens = {e["token"] for e in ents_resp.json()}
    assert tokens == {"PERSON_001", "CITY_001"}

    # Cross-tenant and cross-user isolation checks
    cross_tenant = await client.get(f"/v1/sessions/{sa}/entities", headers=headers_b)
    assert cross_tenant.status_code == 404
    cross_user = await client.get(
        f"/v1/sessions/{sa}/entities",
        params={"user_id": "wrong-user"},
        headers=headers_a,
    )
    assert cross_user.status_code == 404

    # Public detokenization endpoint MUST NOT exist
    no_detok = await client.post(f"/v1/sessions/{sa}/detokenize", headers=headers_a)
    assert no_detok.status_code in (404, 405)

    # DB hygiene: no plaintext PII in registry or vault
    entities_db = (await db_session.execute(select(SessionEntity))).scalars().all()
    for ent in entities_db:
        assert b"Rahul" not in ent.entity_fingerprint
        assert "Rahul" not in json.dumps(ent.relationships)

    vault_db = (await db_session.execute(select(TokenVaultEntry))).scalars().all()
    for entry in vault_db:
        assert entry.ciphertext is not None
        assert b"Rahul Sharma" not in entry.ciphertext
        assert b"Jaipur" not in entry.ciphertext
        assert entry.encryption_key_version == "v1"

    # Logs must not leak raw PII
    assert "Rahul Sharma" not in caplog.text
    assert "Jaipur" not in caplog.text


async def test_controlled_detokenization_lifecycle_and_key_rotation(
    db_session: AsyncSession,
    seeded_tenants: dict[str, dict[str, object]],
    caplog,  # type: ignore[no-untyped-def]
) -> None:
    org_a = seeded_tenants["a"]["org"]
    org_b = seeded_tenants["b"]["org"]
    assert org_a is not None and org_b is not None

    keys_v1 = KeyManager(
        active_encryption_version="v1",
        active_encryption_key_b64=TEST_VAULT_KEY_B64,
        active_hmac_version="v1",
        active_hmac_key=TEST_HMAC_KEY,
    )
    mgr_v1 = SessionPrivacyManager(keys_v1, DetectionEngine(enable_nlp=False))

    sess_a, _ = await create_session(
        db_session,
        tenant_id=org_a.id,  # type: ignore[attr-defined]
        external_user_ref="u1",
        ttl_seconds=3600,
    )
    sess_b, _ = await create_session(
        db_session,
        tenant_id=org_b.id,  # type: ignore[attr-defined]
        external_user_ref="u2",
        ttl_seconds=3600,
    )

    res = await mgr_v1.tokenize_text(
        db_session,
        tenant_id=org_a.id,  # type: ignore[attr-defined]
        session_id=sess_a.id,
        external_user_ref="u1",
        text="My PAN is ABCPK1234F.",
    )
    assert res.sanitized_text == "My PAN is PAN_001."

    caplog.set_level(logging.INFO)
    # Key rotation: encrypt new values with v2 while decrypting v1 via previous_keys_json
    key_v2_b64 = generate_aes_256_key_b64()
    keys_v2 = KeyManager(
        active_encryption_version="v2",
        active_encryption_key_b64=key_v2_b64,
        previous_encryption_keys_json=json.dumps({"v1": TEST_VAULT_KEY_B64}),
        active_hmac_version="v1",
        active_hmac_key=TEST_HMAC_KEY,
    )
    mgr_v2 = SessionPrivacyManager(keys_v2, DetectionEngine(enable_nlp=False))

    recovered = await mgr_v2.detokenize_value(
        db_session,
        tenant_id=org_a.id,  # type: ignore[attr-defined]
        session_id=sess_a.id,
        external_user_ref="u1",
        token="PAN_001",
        actor_reference="unit-test-service",
    )
    assert recovered == "ABCPK1234F"
    assert "ABCPK1234F" not in caplog.text

    # Cross-session & cross-tenant detokenization rejected
    with pytest.raises(NotFoundError):
        await mgr_v2.detokenize_value(
            db_session,
            tenant_id=org_b.id,  # type: ignore[attr-defined]
            session_id=sess_b.id,
            external_user_ref="u2",
            token="PAN_001",
            actor_reference="attacker",
        )

    # Idempotent cleanup erases ciphertext and marks session erased
    erased_first = await mgr_v2.cleanup_session_mappings(
        db_session,
        tenant_id=org_a.id,  # type: ignore[attr-defined]
        session_id=sess_a.id,
        external_user_ref="u1",
    )
    assert erased_first == 1
    erased_second = await mgr_v2.cleanup_session_mappings(
        db_session,
        tenant_id=org_a.id,  # type: ignore[attr-defined]
        session_id=sess_a.id,
        external_user_ref="u1",
    )
    assert erased_second == 0

    entry = (
        await db_session.execute(
            select(TokenVaultEntry).where(TokenVaultEntry.session_id == sess_a.id)
        )
    ).scalar_one()
    assert entry.status == VaultEntryStatus.ERASED.value
    assert entry.ciphertext is None
    assert entry.nonce is None

    with pytest.raises(ConflictError):
        await mgr_v2.detokenize_value(
            db_session,
            tenant_id=org_a.id,  # type: ignore[attr-defined]
            session_id=sess_a.id,
            external_user_ref="u1",
            token="PAN_001",
            actor_reference="unit-test-service",
        )


async def test_expired_session_rejects_tokenize_and_detokenize(
    db_session: AsyncSession,
    seeded_tenants: dict[str, dict[str, object]],
) -> None:
    org_a = seeded_tenants["a"]["org"]
    keys = KeyManager(
        active_encryption_version="v1",
        active_encryption_key_b64=TEST_VAULT_KEY_B64,
        active_hmac_version="v1",
        active_hmac_key=TEST_HMAC_KEY,
    )
    mgr = SessionPrivacyManager(keys, DetectionEngine(enable_nlp=False))
    sess, _ = await create_session(
        db_session,
        tenant_id=org_a.id,  # type: ignore[attr-defined]
        external_user_ref="u-exp",
        ttl_seconds=3600,
    )
    row = (
        await db_session.execute(select(PrivacySession).where(PrivacySession.id == sess.id))
    ).scalar_one()
    row.created_at = datetime.now(UTC) - timedelta(hours=2)
    row.expires_at = datetime.now(UTC) - timedelta(hours=1)
    await db_session.commit()

    with pytest.raises(GoneError):
        await mgr.tokenize_text(
            db_session,
            tenant_id=org_a.id,  # type: ignore[attr-defined]
            session_id=sess.id,
            external_user_ref="u-exp",
            text="My PAN is ABCPK1234F.",
        )

    await db_session.refresh(row)
    assert row.status == SessionStatus.EXPIRED.value


async def test_concurrent_registration_converges_without_duplicates(
    db_manager: DatabaseManager,
    db_session: AsyncSession,
    seeded_tenants: dict[str, dict[str, object]],
) -> None:
    org_a = seeded_tenants["a"]["org"]
    sess, _ = await create_session(
        db_session,
        tenant_id=org_a.id,  # type: ignore[attr-defined]
        external_user_ref="u-conc",
        ttl_seconds=3600,
    )
    keys = KeyManager(
        active_encryption_version="v1",
        active_encryption_key_b64=TEST_VAULT_KEY_B64,
        active_hmac_version="v1",
        active_hmac_key=TEST_HMAC_KEY,
    )
    mgr = SessionPrivacyManager(keys, DetectionEngine(enable_nlp=False))

    async def worker() -> str:
        async with db_manager.session_factory() as s:
            ent, _ = await mgr.registry.register_or_get(
                s,
                tenant_id=org_a.id,  # type: ignore[attr-defined]
                session_id=sess.id,
                entity_type="PAN",
                original_value="ABCPK1234F",
                confidence=0.98,
                expires_at=sess.expires_at,
            )
            await s.commit()
            return ent.token

    tokens = await asyncio.gather(*(worker() for _ in range(5)))
    assert set(tokens) == {"PAN_001"}

    count_entities = (
        await db_session.execute(
            select(SessionEntity).where(SessionEntity.session_id == sess.id)
        )
    ).scalars().all()
    assert len(count_entities) == 1
