"""Privacy-aware RAG service integrating ingestion, retrieval, gateway, and erasure."""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import record_audit_event
from app.core.exceptions import NotFoundError
from app.detection.engine import DetectionEngine
from app.gateway.orchestrator import AIGatewayOrchestrator
from app.models.rag import (
    DocumentStatus,
    RagAccessPermission,
    RagDocument,
    RagDocumentChunk,
    RagDocumentEntity,
    RagDocumentVersion,
    RagProcessingJob,
)
from app.rag.chunker import chunk_sanitized_text
from app.rag.doc_sanitizer import sanitize_document_text
from app.rag.embeddings import EmbeddingProvider
from app.rag.extractors import extract_document_text
from app.rag.vector_store import VectorPoint, VectorStore
from app.services.policy_service import resolve_active_policy
from app.vault.key_manager import KeyManager


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    document_id: str
    document_version: int
    chunk_id: str
    chunk_index: int
    score: float
    text: str
    section_ref: str | None = None
    page_number: int | None = None


class RagService:
    """Coordinates privacy-aware document ingestion, retrieval, RAG chat, and erasure."""

    def __init__(
        self,
        *,
        detection_engine: DetectionEngine,
        key_manager: KeyManager,
        embedding_provider: EmbeddingProvider,
        vector_store: VectorStore,
    ) -> None:
        self.detection_engine = detection_engine
        self.key_manager = key_manager
        self.embedder = embedding_provider
        self.vector_store = vector_store

    async def ingest_document(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        owner_user_ref: str,
        title: str,
        filename: str,
        data: bytes,
        classification: str = "internal",
        policy_id: uuid.UUID | None = None,
        language: str = "auto",
    ) -> RagDocument:
        """Extract -> Detect -> Policy -> Sanitize -> Chunk -> Embed -> Index."""
        extracted = extract_document_text(data, filename=filename)
        policy = await resolve_active_policy(
            db, tenant_id=tenant_id, policy_id=policy_id, auto_create_default=True
        )

        doc = RagDocument(
            tenant_id=tenant_id,
            owner_user_ref=owner_user_ref,
            title=title,
            safe_filename=extracted.safe_filename,
            mime_type=extracted.mime_type,
            classification=classification,
            status=DocumentStatus.INSPECTING.value,
            current_version=1,
            policy_id=policy.policy_id,
            policy_version=policy.version,
            embedding_model=self.embedder.model_name,
        )
        db.add(doc)
        await db.flush()

        db.add(
            RagAccessPermission(
                tenant_id=tenant_id,
                document_id=doc.id,
                user_ref=owner_user_ref,
                can_read=True,
                can_delete=True,
            )
        )
        job = RagProcessingJob(
            tenant_id=tenant_id,
            document_id=doc.id,
            job_type="ingest",
            status="running",
        )
        db.add(job)
        await db.flush()

        try:
            doc.status = DocumentStatus.SANITIZING.value
            san_res = await sanitize_document_text(
                db,
                tenant_id=tenant_id,
                document_id=doc.id,
                raw_text=extracted.text,
                classification=classification,
                policy=policy,
                detection_engine=self.detection_engine,
                key_manager=self.key_manager,
                language=language,
            )

            chunks = chunk_sanitized_text(san_res.sanitized_text)
            doc.status = DocumentStatus.EMBEDDING.value
            vectors = self.embedder.embed([c.text for c in chunks]) if chunks else []

            doc.status = DocumentStatus.INDEXING.value
            points: list[VectorPoint] = []
            for chunk, vec in zip(chunks, vectors, strict=True):
                point_id = str(uuid.uuid4())
                db.add(
                    RagDocumentChunk(
                        tenant_id=tenant_id,
                        document_id=doc.id,
                        version=1,
                        chunk_index=chunk.chunk_index,
                        qdrant_point_id=point_id,
                        sanitized_text=chunk.text,
                        page_number=chunk.page_number,
                        section_ref=chunk.section_ref,
                        token_count=chunk.token_count,
                    )
                )
                points.append(
                    VectorPoint(
                        point_id=point_id,
                        vector=vec,
                        payload={
                            "tenant_id": str(tenant_id),
                            "document_id": str(doc.id),
                            "document_version": 1,
                            "chunk_index": chunk.chunk_index,
                            "classification": classification,
                            "policy_version": policy.version,
                            "embedding_model": self.embedder.model_name,
                            "section_ref": chunk.section_ref,
                        },
                    )
                )

            if points:
                self.vector_store.upsert(
                    tenant_id=tenant_id,
                    dimension=self.embedder.dimension,
                    points=points,
                )

            db.add(
                RagDocumentVersion(
                    tenant_id=tenant_id,
                    document_id=doc.id,
                    version=1,
                    sanitized_content=san_res.sanitized_text,
                    content_sha256=hashlib.sha256(
                        san_res.sanitized_text.encode("utf-8")
                    ).hexdigest(),
                    policy_id=policy.policy_id,
                    policy_version=policy.version,
                    embedding_model=self.embedder.model_name,
                    chunk_count=len(chunks),
                )
            )
            doc.status = DocumentStatus.READY.value
            doc.updated_at = datetime.now(UTC)
            job.status = "completed"
            job.completed_at = datetime.now(UTC)
            await db.commit()
            await record_audit_event(
                db,
                tenant_id=tenant_id,
                request_id=str(doc.id),
                user_ref=owner_user_ref,
                policy_id=policy.policy_id,
                policy_version=policy.version,
                operation="rag_ingest",
                entity_types=san_res.entity_types,
                entity_count=sum(san_res.actions_summary.values()),
                actions_summary=san_res.actions_summary,
                outcome="sanitized" if san_res.actions_summary else "allowed",
                execution_status="completed",
            )
            await db.refresh(doc)
            return doc
        except Exception as exc:
            await db.rollback()
            raise exc

    async def search(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        user_ref: str,
        query: str,
        top_k: int = 5,
    ) -> list[RetrievedChunk]:
        """Privacy-aware retrieval: ACL filter -> query detection -> vector search -> re-scan."""
        # Only READY documents the user is authorized to read
        acl_stmt = (
            select(RagDocument.id)
            .join(
                RagAccessPermission,
                (RagAccessPermission.tenant_id == RagDocument.tenant_id)
                & (RagAccessPermission.document_id == RagDocument.id),
            )
            .where(
                RagDocument.tenant_id == tenant_id,
                RagDocument.status == DocumentStatus.READY.value,
                RagAccessPermission.user_ref == user_ref,
                RagAccessPermission.can_read.is_(True),
            )
        )
        allowed_ids = [str(did) for did in (await db.execute(acl_stmt)).scalars().all()]
        if not allowed_ids:
            return []

        # Sanitize query before generating embedding
        det = self.detection_engine.detect(query, language="auto")
        safe_query = query
        for span in sorted(det.entities, key=lambda s: s.start, reverse=True):
            marker = f"[{span.entity_type.value}]"
            safe_query = safe_query[: span.start] + marker + safe_query[span.end :]

        query_vec = self.embedder.embed([safe_query])[0]
        hits = self.vector_store.search(
            tenant_id=tenant_id,
            query_vector=query_vec,
            top_k=top_k,
            allowed_document_ids=allowed_ids,
        )
        if not hits:
            return []

        point_ids = [h.point_id for h in hits]
        chunk_rows = {
            c.qdrant_point_id: c
            for c in (
                await db.execute(
                    select(RagDocumentChunk).where(
                        RagDocumentChunk.tenant_id == tenant_id,
                        RagDocumentChunk.qdrant_point_id.in_(point_ids),
                    )
                )
            )
            .scalars()
            .all()
        }

        results: list[RetrievedChunk] = []
        for hit in hits:
            chunk = chunk_rows.get(hit.point_id)
            if chunk is None:
                continue
            if str(chunk.document_id) not in allowed_ids:
                continue
            # Mandatory second-pass re-inspection of retrieved passage before egress
            reinspect = self.detection_engine.detect(chunk.sanitized_text, language="auto")
            passage = chunk.sanitized_text
            for span in sorted(reinspect.entities, key=lambda s: s.start, reverse=True):
                r_marker = f"[REDACTED_{span.entity_type.value}]"
                passage = passage[: span.start] + r_marker + passage[span.end :]
            results.append(
                RetrievedChunk(
                    document_id=str(chunk.document_id),
                    document_version=chunk.version,
                    chunk_id=str(chunk.id),
                    chunk_index=chunk.chunk_index,
                    score=round(hit.score, 4),
                    text=passage,
                    section_ref=chunk.section_ref,
                    page_number=chunk.page_number,
                )
            )

        return results

    async def rag_chat_completion(
        self,
        db: AsyncSession,
        *,
        gateway: AIGatewayOrchestrator,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
        user_ref: str,
        question: str,
        top_k: int = 5,
        model: str | None = None,
    ) -> tuple[Any, list[RetrievedChunk]]:
        """Retrieve authorized passages and route strictly through Phase 4 AI Gateway."""
        passages = await self.search(
            db, tenant_id=tenant_id, user_ref=user_ref, query=question, top_k=top_k
        )
        context_block = "\n\n".join(
            f"[Doc {p.document_id} v{p.document_version} chunk {p.chunk_index}]\n{p.text}"
            for p in passages
        )
        messages: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": (
                    "Answer the user's question using only the sanitized context below."
                ),
            }
        ]
        if context_block:
            messages.append({"role": "system", "content": context_block})
        messages.append({"role": "user", "content": question})

        gateway_res = await gateway.process_chat_completion(
            db,
            tenant_id=tenant_id,
            session_id=session_id,
            external_user_ref=user_ref,
            raw_messages=messages,
            model=model,
            operation="rag_chat_completion",
        )
        return gateway_res, passages

    async def erase_document(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        document_id: uuid.UUID,
        user_ref: str,
    ) -> dict[str, Any]:
        """Erase vectors, chunks, versions, doc-scoped entities, and verify absence."""
        doc = (
            await db.execute(
                select(RagDocument).where(
                    RagDocument.tenant_id == tenant_id,
                    RagDocument.id == document_id,
                )
            )
        ).scalar_one_or_none()
        if doc is None:
            raise NotFoundError("Document not found.")

        doc.status = DocumentStatus.ERASING.value
        await db.flush()

        deleted_vectors = self.vector_store.delete_by_document(
            tenant_id=tenant_id, document_id=document_id
        )
        await db.execute(
            delete(RagDocumentChunk).where(
                RagDocumentChunk.tenant_id == tenant_id,
                RagDocumentChunk.document_id == document_id,
            )
        )
        await db.execute(
            delete(RagDocumentVersion).where(
                RagDocumentVersion.tenant_id == tenant_id,
                RagDocumentVersion.document_id == document_id,
            )
        )
        await db.execute(
            delete(RagDocumentEntity).where(
                RagDocumentEntity.tenant_id == tenant_id,
                RagDocumentEntity.document_id == document_id,
            )
        )
        await db.flush()

        # Verify absence across vector store and PostgreSQL derived tables
        remaining_vectors = self.vector_store.count_by_document(
            tenant_id=tenant_id, document_id=document_id
        )
        remaining_chunks = int(
            (
                await db.execute(
                    select(func.count(RagDocumentChunk.id)).where(
                        RagDocumentChunk.tenant_id == tenant_id,
                        RagDocumentChunk.document_id == document_id,
                    )
                )
            ).scalar_one()
            or 0
        )
        verified = remaining_vectors == 0 and remaining_chunks == 0
        if verified:
            doc.status = DocumentStatus.ERASED.value
            doc.erased_at = datetime.now(UTC)
            doc.storage_ref = None
        await db.commit()

        await record_audit_event(
            db,
            tenant_id=tenant_id,
            request_id=str(document_id),
            user_ref=user_ref,
            operation="rag_document_erasure",
            outcome="erased" if verified else "partial_failure",
            execution_status="completed" if verified else "failed",
        )
        return {
            "document_id": str(document_id),
            "status": doc.status,
            "verified": verified,
            "deleted_vectors": deleted_vectors,
            "remaining_vectors": remaining_vectors,
            "remaining_chunks": remaining_chunks,
        }
