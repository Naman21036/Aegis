"""Comprehensive Phase 7 tests: ingestion, sanitization, retrieval isolation, gateway, erasure."""

from __future__ import annotations

import base64
import io
import json

import pytest
from docx import Document as DocxDocument
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import AppError
from app.db.session import DatabaseManager
from app.main import create_app
from app.models.rag import RagDocumentChunk, RagDocumentEntity, RagDocumentVersion
from app.rag.chunker import chunk_sanitized_text
from app.rag.extractors import extract_document_text, sanitize_filename
from tests.conftest import FakeRedisManager
from tests.test_gateway import RecordingProviderAdapter


def _make_docx_bytes(text: str) -> bytes:
    buf = io.BytesIO()
    doc = DocxDocument()
    doc.add_paragraph(text)
    doc.save(buf)
    return buf.getvalue()


def test_extractors_security_and_chunking() -> None:
    assert sanitize_filename("../../etc/passwd.txt") == "passwd.txt"

    # Valid DOCX extracted
    docx_data = _make_docx_bytes("Project policy notes for internal review.")
    ext = extract_document_text(docx_data, filename="policy.docx")
    assert "Project policy notes" in ext.text

    # Spoofed PDF header rejected
    with pytest.raises(AppError):
        extract_document_text(b"not a real pdf", filename="fake.pdf")

    # Unsupported extension rejected
    with pytest.raises(AppError):
        extract_document_text(b"binary", filename="malware.exe")

    # Privacy-aware chunker keeps tokens intact
    text = "# Section One\n\nCustomer DOC_PERSON_001 submitted DOC_PAN_001.\n\nFollow up details."
    chunks = chunk_sanitized_text(text, max_chars=80, overlap_chars=15)
    assert len(chunks) >= 1
    joined = " ".join(c.text for c in chunks)
    assert "DOC_PERSON_001" in joined
    assert "DOC_PAN_001" in joined


async def test_rag_end_to_end_sanitization_isolation_gateway_and_erasure(
    test_settings: Settings,
    db_manager: DatabaseManager,
    fake_redis: FakeRedisManager,
    db_session: AsyncSession,
    seeded_tenants: dict[str, dict[str, object]],
) -> None:
    key_a: str = seeded_tenants["a"]["raw_key"]  # type: ignore[assignment]
    key_b: str = seeded_tenants["b"]["raw_key"]  # type: ignore[assignment]
    headers_a = {"Authorization": f"Bearer {key_a}"}
    provider = RecordingProviderAdapter(reply_text="Summary based on DOC_PERSON_001 context.")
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
        # Health check
        health = await ac.get("/v1/rag/health")
        assert health.status_code == 200
        assert health.json()["vector_store_healthy"] is True

        # Upload synthetic document containing PII
        raw_doc = (
            "# Onboarding Record\n\n"
            "My name is Rahul Sharma and PAN is ABCPK1234F. "
            "Contact email is rahul.rag@example.com in Jaipur."
        )
        upload = await ac.post(
            "/v1/rag/documents",
            json={
                "user_id": "owner-a",
                "title": "Onboarding",
                "filename": "../../onboarding.md",
                "content_base64": base64.b64encode(raw_doc.encode("utf-8")).decode("ascii"),
            },
            headers=headers_a,
        )
        assert upload.status_code == 201
        doc_body = upload.json()
        doc_id = doc_body["id"]
        assert doc_body["status"] == "READY"
        assert doc_body["safe_filename"] == "onboarding.md"

        # Verify ZERO plaintext PII in DB chunks, versions, or encrypted entity mappings
        versions = (await db_session.execute(select(RagDocumentVersion))).scalars().all()
        chunks = (await db_session.execute(select(RagDocumentChunk))).scalars().all()
        entities = (await db_session.execute(select(RagDocumentEntity))).scalars().all()
        assert len(versions) == 1
        assert len(chunks) >= 1
        assert len(entities) >= 3
        for raw in ("Rahul Sharma", "ABCPK1234F", "rahul.rag@example.com", "Jaipur"):
            assert raw not in versions[0].sanitized_content
            for ch in chunks:
                assert raw not in ch.sanitized_text
            for ent in entities:
                assert ent.ciphertext is not None
                assert raw.encode("utf-8") not in ent.ciphertext

        # Authorized owner retrieves sanitized passages
        search_ok = await ac.post(
            "/v1/rag/search",
            json={"user_id": "owner-a", "query": "Onboarding record email", "top_k": 3},
            headers=headers_a,
        )
        assert search_ok.status_code == 200
        assert len(search_ok.json()["results"]) >= 1
        assert "ABCPK1234F" not in search_ok.text

        # Different user inside SAME tenant gets zero results (ACL enforcement)
        search_other_user = await ac.post(
            "/v1/rag/search",
            json={"user_id": "unauthorized-user", "query": "Onboarding record", "top_k": 3},
            headers=headers_a,
        )
        assert search_other_user.status_code == 200
        assert search_other_user.json()["results"] == []

        # Cross-tenant cannot read document metadata
        cross = await ac.get(
            f"/v1/rag/documents/{doc_id}",
            headers={"Authorization": f"Bearer {key_b}"},
        )
        assert cross.status_code in (403, 404)

        # RAG chat completion goes through Phase 4 AI Gateway with zero raw PII egress
        sess_id = (
            await ac.post("/v1/sessions", json={"user_id": "owner-a"}, headers=headers_a)
        ).json()["session_id"]

        rag_chat = await ac.post(
            "/v1/rag/chat/completions",
            json={
                "session_id": sess_id,
                "user_id": "owner-a",
                "question": "Summarize onboarding record",
                "top_k": 3,
            },
            headers=headers_a,
        )
        assert rag_chat.status_code == 200
        assert len(rag_chat.json()["citations"]) >= 1
        outbound_str = json.dumps([m.content for m in provider.requests[0].messages])
        for raw in ("Rahul Sharma", "ABCPK1234F", "rahul.rag@example.com", "Jaipur"):
            assert raw not in outbound_str

        # Erase document -> vectors, chunks, versions, doc entities deleted & verified
        del_resp = await ac.delete(f"/v1/rag/documents/{doc_id}", headers=headers_a)
        assert del_resp.status_code == 200
        assert del_resp.json()["status"] == "ERASED"
        assert del_resp.json()["verified"] is True
        assert del_resp.json()["remaining_vectors"] == 0
        assert del_resp.json()["remaining_chunks"] == 0

        # Post-erasure retrieval returns empty
        after_del = await ac.post(
            "/v1/rag/search",
            json={"user_id": "owner-a", "query": "Onboarding record", "top_k": 3},
            headers=headers_a,
        )
        assert after_del.status_code == 200
        assert after_del.json()["results"] == []
