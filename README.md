# DPDP Shield

**DPDP Shield** is a self-hosted AI privacy gateway positioned between integrating applications and external large language model (LLM) providers. Before a request leaves the self-hosted boundary, DPDP Shield inspects the full conversation, detects personal information, enforces deterministic privacy policies, applies session-scoped pseudonymization, and forwards only a sanitized payload.

> **Positioning Notice:** DPDP Shield provides DPDP-aligned technical privacy controls. It is **not** a legal certification and does **not** guarantee DPDP Act compliance. Technical masking and pseudonymization do not replace lawful processing, notices, consent, organisational accountability, retention rules, or legal review.

---

## Project Status

- **Current Phase:** Phase 8 — Enterprise Dashboard, Design System & Production Hardening (**Complete**)
- **Completed Phases:** All 9 phases (**Phase 0 through Phase 8**)
- **Dashboard (`frontend/`):** Next.js App Router + TypeScript + Tailwind CSS + TanStack Query + Recharts implementing all 13 routes (`/dashboard/overview`, `gateway`, `analytics`, `detection`, `sessions`, `policies`, `lineage`, `erasure`, `rag`, `providers`, `infrastructure`, `team`, `settings`) with AEGIS dark/light semantic design tokens (`#101522`, `#55E6C1`, `#7C83FF`, `#35B8F4`, `#F4B860`, `#FF647C`), real backend API integration, zero fake metrics, and Docker Compose standalone build.
- **Docs:** See [`docs/design-system.md`](docs/design-system.md), [`docs/dashboard-architecture.md`](docs/dashboard-architecture.md), and [`docs/production-readiness.md`](docs/production-readiness.md).

---

## Local Development Setup (Phase 1)

### 1. Environment Variables
```bash
cp .env.example .env
# Generate a strong SECRET_KEY:
python -c "import secrets; print(secrets.token_urlsafe(32))"
# Update SECRET_KEY and POSTGRES_PASSWORD in .env (never commit .env)
```

### 2. Run with Docker Compose (Recommended)
```bash
docker compose -f infrastructure/docker-compose.yml --env-file .env up -d --build
docker compose -f infrastructure/docker-compose.yml --env-file .env exec backend alembic upgrade head
curl http://127.0.0.1:8000/v1/health
```

### 3. Run Locally with Python
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate      # Windows (or: source .venv/bin/activate)
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload
```

### 4. Testing and Linting
```bash
cd backend
pytest -v
ruff check app tests migrations
```

### 5. API Authentication
All `/v1/sessions` endpoints require a tenant-scoped Bearer API key:
```text
Authorization: Bearer dpdp_<secret_token>
```
Keys are stored solely as keyed `HMAC-SHA-256` digests in `api_keys` (never plaintext). Tenant identity is always derived from the authenticated credential, never from client-supplied request fields. Scopes required: `sessions:write` (`POST`), `sessions:read` (`GET`), `sessions:delete` (`DELETE`).

---

## Core Architecture Principles

- **Self-hosted modular monolith:** Python 3.12+ / FastAPI, PostgreSQL, Redis, and Docker Compose. No AWS or managed cloud dependencies.
- **Separation of concerns:** Detection, deterministic policy enforcement, session/vault management, and provider integration (Mistral AI first) are isolated modules.
- **Session-scoped pseudonymization:** Consistent tokens within one bounded `(tenant_id, session_id)`, encrypted original values in `token_vault` (`AES-256-GCM`), keyed duplicate detection (`HMAC-SHA-256`), and zero cross-session/cross-tenant access.
- **Fail closed:** Mandatory privacy inspection failures never bypass sanitization or silently forward uninspected requests.
- **Privacy-safe telemetry:** Raw prompts, completions, original PII, vault contents, and auth headers are excluded from ordinary detection/audit tables, logs, traces, and metrics.

---

### Phase 5 Documentation
- [`docs/privacy-policy-engine.md`](docs/privacy-policy-engine.md) — Deterministic policy evaluation, versioning, and APIs
- [`docs/audit-system.md`](docs/audit-system.md) — Immutable metadata-only audit events and query filters
- [`docs/data-lineage.md`](docs/data-lineage.md) — Per-stage gateway request lineage
- [`docs/provider-governance.md`](docs/provider-governance.md) — External retention transparency & opt-in live Mistral verification
- [`docs/multimodal-security.md`](docs/multimodal-security.md) — Image validation, fail-closed OCR gate, and SSRF protection
- [`docs/observability.md`](docs/observability.md) — Low-cardinality Prometheus metrics, OpenTelemetry, and Grafana dashboard
- [`docs/security-model.md`](docs/security-model.md) — Consolidated Phases 0–5 security model summary

### Phase 4 Documentation
- [`docs/ai-gateway.md`](docs/ai-gateway.md) — 12-step gateway lifecycle, fail-closed guarantees, and module boundaries
- [`docs/provider-integration.md`](docs/provider-integration.md) — Mistral async HTTPX adapter, retries, error mapping, and retention notice
- [`docs/conversation-processing.md`](docs/conversation-processing.md) — Full-history normalization, supported/unsupported structures, and tool arguments
- [`docs/response-security.md`](docs/response-security.md) — Untrusted response scanning, redact/block actions, and no blind detokenization

### Phase 3 Documentation
- [`docs/session-privacy-manager.md`](docs/session-privacy-manager.md) — Token generation, reuse, normalization, concurrency, lifecycle, and APIs
- [`docs/token-vault-security.md`](docs/token-vault-security.md) — AES-256-GCM, unique nonces, AAD binding, HMAC-SHA-256, and internal detokenization
- [`docs/key-management.md`](docs/key-management.md) — External key storage, generation, versioning, rotation, and backup assumptions

### Phase 2 Documentation
- [`docs/pii-detection.md`](docs/pii-detection.md) — Detection architecture, recognizers, overlap resolution, graceful NLP degradation, and API integration
- [`docs/supported-entities.md`](docs/supported-entities.md) — All 14 supported entity types, validation statuses, and language caveats
- [`docs/detection-evaluation.md`](docs/detection-evaluation.md) — Reproducible synthetic evaluation results, error analysis, and latency benchmarks

## Phase 0 Documentation

| Document | Purpose |
| :--- | :--- |
| [`plan (3).md`](plan%20(3).md) | Primary product, architecture, technology, and 9-phase roadmap source of truth |
| [`docs/architecture.md`](docs/architecture.md) | System overview, modular monolith architecture, request lifecycle, SessionVault, encryption/key management, storage, Mistral boundary, erasure lifecycle, Docker Compose topology, and Mermaid diagrams |
| [`docs/threat-model.md`](docs/threat-model.md) | Assets, trust boundaries, threat actors, STRIDE assessment, residual risks, and security assumptions |
| [`docs/database-design.md`](docs/database-design.md) | Entity definitions, composite tenant/session isolation constraints, vault encryption & key version metadata, indexes, retention/erasure states, and Mermaid ER diagram |
| [`docs/api-reference.md`](docs/api-reference.md) | Planned `/v1` API contracts, auth/authz, request/response schemas, validation, and error semantics (all explicitly marked `PLANNED`) |
| [`docs/adr/`](docs/adr/README.md) | 8 Architecture Decision Records covering monolith, self-hosted deployment, PostgreSQL/Redis, pseudonymization, crypto, Mistral, deterministic policies, and full history inspection |

---

## Phase 0 Completion Checklist

| Requirement (from `plan (3).md`) | Status | Evidence |
| :--- | :--- | :--- |
| Finalize product requirements and non-goals | Done | [`docs/architecture.md`](docs/architecture.md#1-system-overview-and-component-responsibilities), [`README.md`](README.md) |
| Draw architecture and data-flow diagrams | Done | System architecture, request lifecycle sequence, erasure state machine, and data-flow Mermaid diagrams in [`docs/architecture.md`](docs/architecture.md) |
| Define tenant, user, and session boundaries | Done | Hierarchy and isolation rules in [`docs/architecture.md`](docs/architecture.md#4-tenant-user-and-session-isolation) and composite FKs in [`docs/database-design.md`](docs/database-design.md#3-detailed-table-definitions--isolation-constraints) |
| Define the complete request lifecycle | Done | 15-step sequence diagram and fail-closed rules in [`docs/architecture.md`](docs/architecture.md#3-component-interactions-and-request-lifecycle) |
| Identify sensitive assets and trust boundaries | Done | Assets A1–A9 and trust boundaries TB-1 to TB-5 in [`docs/threat-model.md`](docs/threat-model.md) |
| Write the threat model | Done | STRIDE assessment covering T-01 through T-23, residual risks, and assumptions in [`docs/threat-model.md`](docs/threat-model.md) |
| Define token format, mapping scope, and encryption design | Done | Session-scoped `HMAC-SHA-256` lookup scope, `AES-256-GCM` with unique nonces + AAD, key versioning, and rotation in [`docs/architecture.md`](docs/architecture.md#5-session-scoped-pseudonymization-and-sessionvault) and [`docs/adr/0005-aes-256-gcm-and-hmac-sha-256.md`](docs/adr/0005-aes-256-gcm-and-hmac-sha-256.md) |
| Define privacy policy actions and failure behaviour | Done | Deterministic actions (`ALLOW`, `MASK`, `REDACT`, `TOKENIZE`, `BLOCK`, `REVIEW`) and fail-closed semantics in [`docs/architecture.md`](docs/architecture.md) and [`docs/adr/0007-deterministic-privacy-policy-enforcement.md`](docs/adr/0007-deterministic-privacy-policy-enforcement.md) |
| Define data retention and erasure states | Done | State machine in [`docs/architecture.md`](docs/architecture.md#9-retention-and-erasure-lifecycle) and state constraints in [`docs/database-design.md`](docs/database-design.md#6-retention--erasure-states-summary) |
| Draft initial database schema and ER diagram | Done | 11 tables, composite constraints, indexes, and Mermaid ER diagram in [`docs/database-design.md`](docs/database-design.md) |
| Draft API contracts | Done | All planned endpoints from `plan (3).md` specified and labeled `PLANNED` in [`docs/api-reference.md`](docs/api-reference.md) |
| Record Architecture Decision Records (ADRs) | Done | 8 ADRs + index in [`docs/adr/README.md`](docs/adr/README.md) |
| Verify self-hosted posture (no AWS/cloud deps) | Done | Enforced across [`docs/architecture.md`](docs/architecture.md#10-self-hosted-docker-compose-deployment-architecture) and [`docs/adr/0002-self-hosted-deployment.md`](docs/adr/0002-self-hosted-deployment.md) |
