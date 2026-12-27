# DPDP Shield — Secure Retrieval & Erasure Integration (Phase 7)

## Secure Retrieval
1. Only `READY` documents authorized via `rag_access_permissions` (`can_read=True`) are eligible.
2. User queries are sanitized before embedding.
3. Vector search enforces tenant collection + backend-computed `allowed_document_ids`.
4. Every retrieved passage undergoes a **second-pass PII detection scan** before returning or entering Phase 4 `AIGatewayOrchestrator`.

## Document Erasure Verification
`DELETE /v1/rag/documents/{document_id}` deletes vectors (`Qdrant`/`InMemory`), `rag_document_chunks`, `rag_document_versions`, and `rag_document_entities`, then verifies `remaining_vectors == 0` and `remaining_chunks == 0` before transitioning the document to `ERASED` and emitting a PII-free `audit_events` record.
