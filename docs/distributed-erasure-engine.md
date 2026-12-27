# DPDP Shield — Distributed Data Erasure Engine (Phase 6)

**Status:** Phase 6 Implemented & Verified
**Modules:** `backend/app/erasure/`, `backend/app/api/erasure.py`, `backend/app/models/erasure.py`

## Architecture
```mermaid
flowchart TB
    API["POST /v1/erasure\n(Authorized Tenant Actor)"] --> ORCH["ErasureOrchestrator"]
    ORCH --> RET["Retention & Legal Hold Check"]
    ORCH --> DISC["Data Discovery\n(PostgreSQL, TokenVault, Redis)"]
    DISC --> MAN["Persist Safe Manifest\n(No Raw PII)"]
    MAN --> TASKS["Create Idempotent\nErasureTasks (PostgreSQL)"]
    TASKS --> CEL["Celery Worker\n(Redis Broker DB 1)"]
    CEL --> AD_V["TokenVault Adapter"]
    CEL --> AD_R["Redis Adapter"]
    CEL --> AD_P["PostgreSQL Adapter"]
    AD_V --> VER["Independent Verification Engine"]
    AD_R --> VER
    AD_P --> VER
    VER --> PG[("PostgreSQL Authoritative State\n& Immutable Audit Events")]
```

## Implemented vs. Planned Backends
- **Implemented:** `token_vault` (`token_vault` + `session_entities`), `redis` (exact namespaced keys), `postgresql` (`privacy_sessions`, preserving immutable `audit_events`).
- **Not yet integrated:** `qdrant` (Phase 7 RAG) and local object storage (not yet introduced).
- **Third-party caveat:** Erasure does **not** guarantee deletion from external LLM provider logs/backups (e.g., Mistral) or offline PostgreSQL backups until they rotate out.
