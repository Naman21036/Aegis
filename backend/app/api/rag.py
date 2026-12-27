"""Privacy-aware RAG API endpoints (Phase 7)."""

from __future__ import annotations

import base64
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db_session, get_gateway_orchestrator, require_scope
from app.core.exceptions import AppError, NotFoundError
from app.gateway.orchestrator import AIGatewayOrchestrator
from app.models.rag import RagDocument, RagDocumentChunk
from app.rag.service import RagService
from app.services.auth_service import AuthenticatedTenant

router = APIRouter(prefix="/rag", tags=["rag"])


class RagDocumentUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(..., min_length=1, max_length=255)
    title: str = Field(..., min_length=1, max_length=255)
    filename: str = Field(..., min_length=1, max_length=255)
    content_base64: str = Field(..., min_length=1)
    classification: str = Field(default="internal", min_length=1, max_length=64)
    policy_id: uuid.UUID | None = None
    language: str = "auto"


class RagDocumentResponse(BaseModel):
    id: uuid.UUID
    owner_user_ref: str
    title: str
    safe_filename: str
    mime_type: str
    classification: str
    status: str
    current_version: int
    policy_version: int | None = None
    embedding_model: str | None = None
    created_at: datetime
    erased_at: datetime | None = None


class RagSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(..., min_length=1, max_length=255)
    query: str = Field(..., min_length=1, max_length=4000)
    top_k: int = Field(default=5, ge=1, le=20)


class RagChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: uuid.UUID
    user_id: str = Field(..., min_length=1, max_length=255)
    question: str = Field(..., min_length=1, max_length=4000)
    top_k: int = Field(default=5, ge=1, le=20)
    model: str | None = None


def _get_rag(request: Request) -> RagService:
    return request.app.state.rag_service


def _serialize_doc(doc: RagDocument) -> RagDocumentResponse:
    return RagDocumentResponse(
        id=doc.id,
        owner_user_ref=doc.owner_user_ref,
        title=doc.title,
        safe_filename=doc.safe_filename,
        mime_type=doc.mime_type,
        classification=doc.classification,
        status=doc.status,
        current_version=doc.current_version,
        policy_version=doc.policy_version,
        embedding_model=doc.embedding_model,
        created_at=doc.created_at,
        erased_at=doc.erased_at,
    )


@router.get("/health")
async def rag_health(request: Request) -> dict[str, Any]:
    rag = _get_rag(request)
    return {
        "status": "ok" if rag.vector_store.health() else "degraded",
        "embedding_model": rag.embedder.model_name,
        "embedding_dimension": rag.embedder.dimension,
        "vector_store_healthy": rag.vector_store.health(),
    }


@router.post("/documents", response_model=RagDocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document_endpoint(
    payload: RagDocumentUploadRequest,
    request: Request,
    tenant: AuthenticatedTenant = Depends(require_scope("rag:write")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> RagDocumentResponse:
    try:
        raw_bytes = base64.b64decode(payload.content_base64.encode("utf-8"), validate=True)
    except Exception as exc:
        raise AppError(
            code="invalid_base64",
            message="Document content must be valid base64.",
            status_code=422,
        ) from exc

    doc = await _get_rag(request).ingest_document(
        db,
        tenant_id=tenant.tenant_id,
        owner_user_ref=payload.user_id,
        title=payload.title,
        filename=payload.filename,
        data=raw_bytes,
        classification=payload.classification,
        policy_id=payload.policy_id,
        language=payload.language,
    )
    return _serialize_doc(doc)


@router.get("/documents", response_model=list[RagDocumentResponse])
async def list_documents_endpoint(
    tenant: AuthenticatedTenant = Depends(require_scope("rag:read")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> list[RagDocumentResponse]:
    docs = list(
        (
            await db.execute(
                select(RagDocument)
                .where(RagDocument.tenant_id == tenant.tenant_id)
                .order_by(RagDocument.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [_serialize_doc(d) for d in docs]


@router.get("/documents/{document_id}", response_model=RagDocumentResponse)
async def get_document_endpoint(
    document_id: uuid.UUID,
    tenant: AuthenticatedTenant = Depends(require_scope("rag:read")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> RagDocumentResponse:
    doc = (
        await db.execute(
            select(RagDocument).where(
                RagDocument.tenant_id == tenant.tenant_id,
                RagDocument.id == document_id,
            )
        )
    ).scalar_one_or_none()
    if doc is None:
        raise NotFoundError("Document not found.")
    return _serialize_doc(doc)


@router.get("/documents/{document_id}/chunks")
async def get_document_chunks_endpoint(
    document_id: uuid.UUID,
    tenant: AuthenticatedTenant = Depends(require_scope("rag:read")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> list[dict[str, Any]]:
    rows = list(
        (
            await db.execute(
                select(RagDocumentChunk)
                .where(
                    RagDocumentChunk.tenant_id == tenant.tenant_id,
                    RagDocumentChunk.document_id == document_id,
                )
                .order_by(RagDocumentChunk.chunk_index.asc())
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "chunk_id": str(c.id),
            "chunk_index": c.chunk_index,
            "version": c.version,
            "section_ref": c.section_ref,
            "page_number": c.page_number,
            "token_count": c.token_count,
        }
        for c in rows
    ]


@router.delete("/documents/{document_id}")
async def delete_document_endpoint(
    document_id: uuid.UUID,
    request: Request,
    tenant: AuthenticatedTenant = Depends(require_scope("rag:delete")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> dict[str, Any]:
    return await _get_rag(request).erase_document(
        db,
        tenant_id=tenant.tenant_id,
        document_id=document_id,
        user_ref=f"api_key:{tenant.api_key_id}",
    )


@router.post("/search")
async def rag_search_endpoint(
    payload: RagSearchRequest,
    request: Request,
    tenant: AuthenticatedTenant = Depends(require_scope("rag:read")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> dict[str, Any]:
    hits = await _get_rag(request).search(
        db,
        tenant_id=tenant.tenant_id,
        user_ref=payload.user_id,
        query=payload.query,
        top_k=payload.top_k,
    )
    return {
        "results": [
            {
                "document_id": h.document_id,
                "document_version": h.document_version,
                "chunk_id": h.chunk_id,
                "chunk_index": h.chunk_index,
                "score": h.score,
                "text": h.text,
                "section_ref": h.section_ref,
            }
            for h in hits
        ]
    }


@router.post("/chat/completions")
async def rag_chat_endpoint(
    payload: RagChatRequest,
    request: Request,
    tenant: AuthenticatedTenant = Depends(require_scope("gateway:invoke")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    gateway: AIGatewayOrchestrator = Depends(get_gateway_orchestrator),  # noqa: B008
) -> dict[str, Any]:
    gw_res, passages = await _get_rag(request).rag_chat_completion(
        db,
        gateway=gateway,
        tenant_id=tenant.tenant_id,
        session_id=payload.session_id,
        user_ref=payload.user_id,
        question=payload.question,
        top_k=payload.top_k,
        model=payload.model,
    )
    return {
        "request_id": gw_res.request_id,
        "session_id": gw_res.session_id,
        "provider": gw_res.provider,
        "model": gw_res.model,
        "message": {"role": gw_res.message.role, "content": gw_res.message.content},
        "citations": [
            {
                "document_id": p.document_id,
                "document_version": p.document_version,
                "chunk_index": p.chunk_index,
                "score": p.score,
            }
            for p in passages
        ],
        "privacy_metadata": {
            "outcome": gw_res.outcome,
            "policy_version": gw_res.policy_version,
            "entities_detected": gw_res.entities_detected,
            "response_scan_outcome": gw_res.response_scan_outcome,
        },
    }
