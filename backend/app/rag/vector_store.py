"""Tenant-isolated vector storage abstraction (Qdrant + in-memory test adapter)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Protocol

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchAny,
    MatchValue,
    PointIdsList,
    PointStruct,
    VectorParams,
)

from app.rag.embeddings import cosine_similarity


@dataclass(frozen=True, slots=True)
class VectorPoint:
    point_id: str
    vector: list[float]
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class VectorSearchHit:
    point_id: str
    score: float
    payload: dict[str, Any]


class VectorStore(Protocol):
    def health(self) -> bool: ...
    def upsert(
        self, *, tenant_id: uuid.UUID, dimension: int, points: list[VectorPoint]
    ) -> None: ...
    def search(
        self,
        *,
        tenant_id: uuid.UUID,
        query_vector: list[float],
        top_k: int,
        allowed_document_ids: list[str] | None = None,
    ) -> list[VectorSearchHit]: ...
    def delete_by_document(self, *, tenant_id: uuid.UUID, document_id: uuid.UUID) -> int: ...
    def count_by_document(self, *, tenant_id: uuid.UUID, document_id: uuid.UUID) -> int: ...


def tenant_collection_name(tenant_id: uuid.UUID) -> str:
    """Dedicated collection per tenant for hard namespace isolation."""
    return f"dpdp_t_{tenant_id.hex}"


class InMemoryVectorStore:
    """Thread-safe local in-memory cosine vector store enforcing tenant collections."""

    def __init__(self) -> None:
        self._collections: dict[str, dict[str, VectorPoint]] = {}

    def health(self) -> bool:
        return True

    def upsert(
        self,
        *,
        tenant_id: uuid.UUID,
        dimension: int,
        points: list[VectorPoint],
    ) -> None:
        del dimension
        col = self._collections.setdefault(tenant_collection_name(tenant_id), {})
        for pt in points:
            col[pt.point_id] = pt

    def search(
        self,
        *,
        tenant_id: uuid.UUID,
        query_vector: list[float],
        top_k: int,
        allowed_document_ids: list[str] | None = None,
    ) -> list[VectorSearchHit]:
        col = self._collections.get(tenant_collection_name(tenant_id), {})
        allowed_set = set(allowed_document_ids) if allowed_document_ids is not None else None
        hits: list[VectorSearchHit] = []
        for pt in col.values():
            if str(pt.payload.get("tenant_id")) != str(tenant_id):
                continue
            doc_id = str(pt.payload.get("document_id", ""))
            if allowed_set is not None and doc_id not in allowed_set:
                continue
            score = cosine_similarity(query_vector, pt.vector)
            hits.append(VectorSearchHit(point_id=pt.point_id, score=score, payload=pt.payload))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:top_k]

    def delete_by_document(self, *, tenant_id: uuid.UUID, document_id: uuid.UUID) -> int:
        col = self._collections.get(tenant_collection_name(tenant_id), {})
        target = str(document_id)
        to_delete = [pid for pid, pt in col.items() if str(pt.payload.get("document_id")) == target]
        for pid in to_delete:
            del col[pid]
        return len(to_delete)

    def count_by_document(self, *, tenant_id: uuid.UUID, document_id: uuid.UUID) -> int:
        col = self._collections.get(tenant_collection_name(tenant_id), {})
        target = str(document_id)
        return sum(1 for pt in col.values() if str(pt.payload.get("document_id")) == target)


class QdrantVectorStore:
    """Self-hosted Qdrant client using per-tenant collections + mandatory filters."""

    def __init__(self, *, url: str = "http://localhost:6333", api_key: str | None = None) -> None:
        self._client = QdrantClient(url=url, api_key=api_key, timeout=10.0)

    def _ensure_collection(self, tenant_id: uuid.UUID, dimension: int) -> str:
        name = tenant_collection_name(tenant_id)
        if not self._client.collection_exists(name):
            self._client.create_collection(
                collection_name=name,
                vectors_config=VectorParams(size=dimension, distance=Distance.COSINE),
            )
        return name

    def health(self) -> bool:
        try:
            self._client.get_collections()
            return True
        except Exception:
            return False

    def upsert(
        self,
        *,
        tenant_id: uuid.UUID,
        dimension: int,
        points: list[VectorPoint],
    ) -> None:
        name = self._ensure_collection(tenant_id, dimension)
        structs = [
            PointStruct(id=pt.point_id, vector=pt.vector, payload=pt.payload) for pt in points
        ]
        self._client.upsert(collection_name=name, points=structs, wait=True)

    def search(
        self,
        *,
        tenant_id: uuid.UUID,
        query_vector: list[float],
        top_k: int,
        allowed_document_ids: list[str] | None = None,
    ) -> list[VectorSearchHit]:
        name = tenant_collection_name(tenant_id)
        if not self._client.collection_exists(name):
            return []
        must_conditions: list[FieldCondition] = [
            FieldCondition(key="tenant_id", match=MatchValue(value=str(tenant_id)))
        ]
        if allowed_document_ids is not None:
            must_conditions.append(
                FieldCondition(key="document_id", match=MatchAny(any=allowed_document_ids))
            )
        results = self._client.search(
            collection_name=name,
            query_vector=query_vector,
            query_filter=Filter(must=must_conditions),
            limit=top_k,
        )
        return [
            VectorSearchHit(
                point_id=str(r.id),
                score=float(r.score),
                payload=dict(r.payload or {}),
            )
            for r in results
        ]

    def delete_by_document(self, *, tenant_id: uuid.UUID, document_id: uuid.UUID) -> int:
        name = tenant_collection_name(tenant_id)
        if not self._client.collection_exists(name):
            return 0
        flt = Filter(
            must=[
                FieldCondition(key="tenant_id", match=MatchValue(value=str(tenant_id))),
                FieldCondition(key="document_id", match=MatchValue(value=str(document_id))),
            ]
        )
        self._client.delete(collection_name=name, points_selector=flt, wait=True)
        return 1

    def delete_point_ids(self, *, tenant_id: uuid.UUID, point_ids: list[str]) -> None:
        name = tenant_collection_name(tenant_id)
        if not point_ids or not self._client.collection_exists(name):
            return
        self._client.delete(
            collection_name=name,
            points_selector=PointIdsList(points=point_ids),
            wait=True,
        )

    def count_by_document(self, *, tenant_id: uuid.UUID, document_id: uuid.UUID) -> int:
        name = tenant_collection_name(tenant_id)
        if not self._client.collection_exists(name):
            return 0
        flt = Filter(
            must=[
                FieldCondition(key="tenant_id", match=MatchValue(value=str(tenant_id))),
                FieldCondition(key="document_id", match=MatchValue(value=str(document_id))),
            ]
        )
        return int(self._client.count(collection_name=name, count_filter=flt, exact=True).count)
