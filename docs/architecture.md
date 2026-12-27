# DPDP Shield — Architecture

**Status:** Phase 0 Baseline (Design Complete; Implementation Not Started)
**Source of Truth:** [`plan (3).md`](../plan%20(3).md)
**Deployment Model:** Self-hosted modular monolith via Docker Compose (no AWS or cloud-provider dependencies)

> **Positioning Notice:** DPDP Shield provides DPDP-aligned technical privacy controls. It is **not** a legal certification and does **not** guarantee compliance with the Digital Personal Data Protection Act (DPDP Act). Technical masking and pseudonymization do not replace lawful basis, privacy notices, consent management, organisational accountability, retention schedules, or legal review.

---

## 1. System Overview and Component Responsibilities

DPDP Shield is an AI privacy gateway positioned between integrating applications and external large language model (LLM) providers. Every outbound AI request is intercepted, inspected for personal information, evaluated against deterministic privacy policies, and sanitized before leaving the self-hosted perimeter.

Its foundational capability is **session-scoped pseudonymization**: within a single bounded session, repeated occurrences of the same entity map to a consistent pseudonymous token (for example, `PERSON_001`). Original values are stored separately in an encrypted token vault scoped to the tenant and session, never exposed to external LLMs, and inaccessible across sessions, users, or tenants.

### Component Responsibilities

| Component | Module Path (Planned) | Core Responsibility | Explicit Non-Responsibility |
| :--- | :--- | :--- | :--- |
| **API Layer** | `backend/app/api/` | HTTP routing, Pydantic validation, tenant auth dependency injection, rate-limit enforcement, structured error responses | Does not execute detection heuristics, policy logic, or raw vault cryptography |
| **Core & Crypto** | `backend/app/core/` | Environment configuration loading, secret validation at startup, authentication primitives (API key hashing, PyJWT, Argon2id), AES-256-GCM and HMAC-SHA-256 helpers | Does not make policy decisions or store plaintext PII |
| **Indian PII Detection Engine** | `backend/app/detection/` | Deterministic regex/format validators (Aadhaar, PAN, phone, email, UPI, IFSC, bank account, passport, voter ID, PIN code) plus NLP/NER (Presidio, spaCy, Hugging Face Transformers) for English, Hindi, and Hinglish | Does **not** decide whether to allow, mask, or block; does **not** call an external LLM for detection |
| **Privacy Policy Engine** | `backend/app/privacy/policy_engine.py` | Evaluates versioned, deterministic policy rules (`ALLOW`, `MASK`, `REDACT`, `TOKENIZE`, `BLOCK`, `REVIEW`) from detection metadata, tenant, purpose, confidence, provider, and operation | Does **not** invoke LLMs to decide security or privacy outcomes |
| **Sanitizer & Masking** | `backend/app/privacy/masking.py`, `tokenization.py` | Deterministic offset-based and structured JSON transformation; handles overlapping spans safely; coordinates token creation/reuse via Session Privacy Manager | Does not bypass outbound inspection or expose vault contents |
| **Session Privacy Manager** | `backend/app/session/` | Session lifecycle (create, validate, expire, close), entity registry management, scoped entity lookup, ownership checks, concurrency control | Does not store encryption keys or send payloads to providers |
| **Secure Token Vault** | `backend/app/vault/` | Encrypted persistence and narrowly authorized retrieval of `token -> original_value` mappings; key version metadata; access auditing without logging values | Never exposed to external LLMs or ordinary dashboard users |
| **AI Privacy Gateway & Orchestrator** | `backend/app/gateway/` | Request normalization, full conversation history inspection, final outbound leak check, provider adapter routing (Mistral first), timeouts/bounded retries | Does not hard-code provider assumptions across business logic |
| **Response Scanner** | `backend/app/privacy/response_scanner.py` | Scans LLM completions, structured outputs, and supported tool arguments before returning to the client | Does not trust provider output as safe by default |
| **Audit & Data Lineage** | `backend/app/audit/` | Records privacy-safe metadata (request ID, tenant ID, protected session ref, entity types, actions, policy version, latency, outcome) | Never stores raw prompts, completions, original identifiers, vault contents, or auth headers |
| **Distributed Erasure Engine** | `backend/app/erasure/` | Idempotent erasure orchestration across PostgreSQL, Redis, Qdrant (Phase 7), and local object storage (when introduced); retries, retention/legal-hold checks, verification | Does not claim guaranteed deletion from third-party LLM provider logs or backups |
| **Privacy-Aware RAG** *(Phase 7)* | `backend/app/rag/` | Document parsing, pre-embedding PII sanitization, tenant/owner-scoped vector storage in Qdrant, retrieval access control, and passage scanning | Not part of the first vertical slice |
| **Admin Dashboard** *(Phase 8)* | `frontend/` | Next.js operator interface for health, detection stats, live metadata, pseudonymous session inspection, policies, lineage, erasure status, and config | Does not display plaintext vault values by default |

---

## 2. Modular Monolith Architecture

DPDP Shield is built as a **self-hosted modular monolith** in Python 3.12+ (FastAPI). Internal domain boundaries are enforced via package separation, explicit interfaces, and strict dependency rules so modules remain independently testable without incurring distributed-systems overhead.

### System Architecture Diagram

```mermaid
flowchart TB
    subgraph External_Client["Client Zone (Untrusted Network)"]
        APP["Integrating Application"]
        ADMIN["Admin / Privacy Operator"]
    end

    subgraph Self_Hosted["Self-Hosted DPDP Shield Perimeter (Docker Compose)"]
        subgraph Frontend_Tier["Frontend"]
            UI["Next.js Dashboard (Phase 8)"]
        end

        subgraph Gateway_Monolith["FastAPI Modular Monolith (backend/app)"]
            API["API Layer + Auth Middleware"]
            ORCH["AI Privacy Gateway Orchestrator"]
            NORM["Conversation Normalizer"]
            DET["Indian PII Detection Engine"]
            POL["Deterministic Policy Engine"]
            SAN["Sanitizer & Tokenizer"]
            SCAN["Final Outbound & Response Scanner"]
            SESS["Session Privacy Manager"]
            VAULT["Secure Token Vault Service"]
            AUD["Audit & Lineage Recorder"]
            ERAS["Erasure Orchestrator"]
            ADAPT["Provider Adapter Interface"]
        end

        subgraph Workers["Background Processing (Phase 6+)"]
            CEL["Celery Worker"]
        end

        subgraph Data_Tier["Local Persistence Tier"]
            PG[("PostgreSQL\n(Tenants, Sessions, Policies,\nEncrypted Vault, Audit, Erasure)")]
            RED[("Redis\n(Cache, Rate Limits, Ephemeral State,\nCelery Broker/Results)")]
            QDR[("Qdrant\n(Sanitized Vectors - Phase 7)")]
            OBJ[("Local Object Storage\n(Documents - When Needed)")]
        end

        subgraph Keys["External-to-DB Key Material"]
            ENV["Key Store / Host Filesystem\n(Strict Permissions, Separate Backup)"]
        end

        subgraph Obs["Observability Tier (Phase 5+/8)"]
            OTEL["OpenTelemetry Collector"]
            PROM["Prometheus"]
            GRAF["Grafana"]
        end
    end

    subgraph External_AI["External Third-Party Zone"]
        MISTRAL["Mistral AI API\n(Default Provider)"]
    end

    APP -->|"HTTPS/TLS + API Key"| API
    ADMIN -->|"HTTPS/TLS + RBAC"| UI
    UI -->|"Authenticated API"| API

    API --> ORCH
    ORCH --> NORM
    NORM --> DET
    DET --> POL
    POL --> SAN
    SAN --> SESS
    SESS --> VAULT
    SAN --> SCAN
    SCAN --> ADAPT
    ADAPT -->|"Sanitized Payload Only"| MISTRAL
    MISTRAL -->|"Untrusted Completion"| SCAN
    ORCH --> AUD
    ORCH --> ERAS

    SESS --> PG
    VAULT --> PG
    AUD --> PG
    POL --> PG
    ERAS --> PG
    ERAS -->|"Enqueue Idempotent Tasks"| RED
    CEL --> RED
    CEL --> PG
    CEL --> QDR
    CEL --> OBJ
    API --> RED

    VAULT -.->|"Load Keys at Startup"| ENV
    SESS -.->|"Load HMAC Key"| ENV

    Gateway_Monolith -.->|"Privacy-Safe Telemetry"| OTEL
    Gateway_Monolith -.->|"Low-Cardinality Metrics"| PROM
    PROM --> GRAF
```

### Module Separation Rules

1. **Detection never enforces policy.** `detection/` returns structured spans (`entity_type`, `start`, `end`, `confidence`, `recognizer_source`, `suggested_action`).
2. **Policy never performs raw NLP or calls providers.** `privacy/policy_engine.py` evaluates deterministic rules against detection output and request context.
3. **Tokenization never bypasses session ownership.** `session/` and `vault/` require verified `(tenant_id, user_id, session_id)` context before any read or write.
4. **Providers are isolated behind an adapter interface.** `gateway/providers/` accepts only already-sanitized, outbound-verified payloads.
5. **Fail closed by default.** Any unexpected failure in detection, policy evaluation, sanitization, outbound inspection, or vault scoping halts the request before contacting an external provider.

---

## 3. Component Interactions and Request Lifecycle

Every `/v1/chat/completions` request follows a strict 15-step pipeline. No shortcut is allowed around mandatory inspection steps.

### Request Lifecycle Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    participant Client as Integrating App
    participant API as FastAPI + Auth
    participant Sess as Session Manager
    participant Norm as Normalizer
    participant Det as Detection Engine
    participant Pol as Policy Engine
    participant Vault as Token Vault
    participant Scan as Outbound/Response Scanner
    participant Mistral as Mistral AI API
    participant Audit as Audit Recorder

    Client->>API: POST /v1/chat/completions (API Key, session_id, messages, tools)
    API->>API: Authenticate tenant API key & check rate limit
    API->>Sess: Verify tenant, user, session ownership, status & expiry
    alt Invalid owner / expired / closed session
        Sess-->>API: Reject (403/404/409/410)
        API->>Audit: Record denied metadata event
        API-->>Client: Safe error response
    end

    API->>API: Validate schema, payload size limits & provider config
    API->>Norm: Build exact outbound conversation + full history + tool payloads
    Norm->>Det: Inspect all messages, prior turns, tool outputs & retrieved content
    alt Mandatory detection fails or times out
        Det-->>API: Error (Fail Closed)
        API->>Audit: Record failure outcome (no raw PII)
        API-->>Client: 503 / safe fail-closed error
    end

    Det-->>Pol: Detected spans (type, offsets, confidence, source)
    Pol->>Pol: Evaluate versioned tenant policy (ALLOW/MASK/REDACT/TOKENIZE/BLOCK/REVIEW)
    alt Policy action is BLOCK
        Pol-->>API: Policy Block Decision
        API->>Audit: Record blocked metadata event
        API-->>Client: 422 / 403 policy-blocked response
    end

    loop For each TOKENIZE span
        Pol->>Sess: Resolve entity (tenant_id, session_id, entity_type, HMAC fingerprint)
        Sess->>Vault: Lookup or transactionally insert AES-256-GCM encrypted mapping
        Vault-->>Sess: Stable session token (e.g., PERSON_001)
    end

    Sess-->>Scan: Apply deterministic offset/structured replacements
    Scan->>Scan: Final outbound check (no known originals / prohibited values)
    alt Residual prohibited value detected
        Scan-->>API: Abort outbound call (Fail Closed)
        API->>Audit: Record outbound check failure
        API-->>Client: Safe error response
    end

    Scan->>Mistral: Send sanitized request only (timeouts + bounded retries)
    Mistral-->>Scan: Model response / structured output / tool args
    Scan->>Det: Scan untrusted response & tool arguments
    Det-->>Pol: Response entity spans
    Pol-->>API: Safe / redacted / blocked response decision
    API->>Audit: Record safe metadata (no raw prompt, completion, or PII)
    API-->>Client: Checked response + safe privacy metadata
```

### Fail-Closed Behaviour

If any of the following fail or time out, DPDP Shield **must not** silently forward an uninspected payload to Mistral or return an uninspected model response:

- Authentication or session ownership verification.
- Request schema validation or size-limit check.
- Mandatory PII detection engine execution.
- Policy resolution or policy evaluation.
- HMAC fingerprinting or vault encryption/lookup for `TOKENIZE` actions.
- Final outbound leakage scan.
- Response scan (when mandatory response scanning is enabled by policy).

---

## 4. Tenant, User, and Session Isolation

Every operation and database record is anchored to an explicit ownership hierarchy:

```text
Tenant (organization / tenant_id)
  ├── API Keys (tenant-scoped, hashed, revocable, scoped permissions)
  ├── Policies (tenant-scoped, versioned)
  └── Users (tenant-scoped application subject references / user_id)
        └── Privacy Sessions (tenant_id + user_id + session_id, status, expires_at)
              ├── Session Entity Registry (pseudonymous metadata only)
              └── Token Vault (encrypted original values + key_version)
```

### Isolation Rules

1. **Tenant isolation:** Every tenant-owned query filters by `tenant_id` derived strictly from the authenticated API credential—never trusted from unverified request body fields.
2. **User isolation:** A session belongs to one `(tenant_id, user_id)` pair. Requests referencing another user's session are rejected.
3. **Session isolation:** Token mappings and entity registries are strictly scoped to `(tenant_id, session_id)`. Session B cannot resolve, reuse, or inspect Session A's mappings—even for the same real-world person.
4. **No global PII-derived tokens:** Tokens are generated sequentially/randomly within the session namespace (e.g., `PERSON_001`). Never derive tokens globally from raw PII or a plain hash of PII.
5. **Defense in depth:** Composite foreign keys in PostgreSQL prevent cross-tenant references even if an application bug occurs. PostgreSQL Row-Level Security (RLS) is recommended as defense in depth, not a replacement for application-layer authorization.
6. **Lifecycle enforcement:** Sessions in `closed`, `expired`, `erasing`, or `erased` states cannot process new completions or resolve vault mappings.

---

## 5. Session-Scoped Pseudonymization and SessionVault

### Pseudonymization vs. Anonymization

- **Pseudonymization** replaces identifying values with reversible, session-scoped tokens (e.g., `Rahul Sharma` → `PERSON_001`, `1234 5678 9012` → `AADHAAR_001`). Because authorized backend operations can reverse the mapping inside the session boundary, pseudonymized data remains **personal data** requiring strict protection.
- **Irreversible anonymization** permanently removes any ability to re-identify the subject. DPDP Shield's SessionVault provides **pseudonymization**, not irreversible anonymization.

### Mapping Lookup Scope and Concurrency

Every lookup or creation in the Session Entity Registry and Token Vault is scoped by the 4-tuple:

`(tenant_id, session_id, entity_type, entity_fingerprint)`

Where `entity_fingerprint` is:

`HMAC-SHA-256(HMAC_SECRET_KEY, canonical_scope_and_normalized_value)`

Canonical normalization (e.g., trimming whitespace, consistent casing where appropriate, removing separator spaces/hyphens for Aadhaar/phone) ensures `"1234 5678 9012"` and `"1234-5678-9012"` resolve to the same token within a session without storing the plaintext value in the index.

To prevent duplicate or conflicting mappings under concurrent requests:

1. Use PostgreSQL transactions with a `UNIQUE (tenant_id, session_id, entity_type, entity_fingerprint)` constraint.
2. Perform insert-on-conflict-return (upsert/select within transaction) so parallel messages converge on the same token.
3. Enforce a sequential or collision-free token allocation per `(tenant_id, session_id, entity_type)`.

### Detokenization Boundary

- Detokenization is strictly an **internal, narrowly authorized backend operation**.
- No general-purpose public detokenization endpoint is planned in the initial release.
- Vault mappings are **never** sent to Mistral or any external LLM.
- Ordinary dashboard views (`Session Inspector`) show only pseudonymous entity metadata (`token`, `entity_type`, `confidence`, `occurrence_count`), not original values.
- Privileged vault access must emit an audit event without recording the decrypted value.

---

## 6. Encryption, HMAC Fingerprinting, and Key Management

| Control | Algorithm / Mechanism | Purpose | Key Storage |
| :--- | :--- | :--- | :--- |
| **Vault encryption at rest** | `AES-256-GCM` (unique 96-bit nonce per encryption) | Authenticated encryption (confidentiality + integrity) of original PII values | `VAULT_ENCRYPTION_KEY` (base64-encoded 32-byte key), kept outside DB and Git |
| **Entity fingerprinting** | `HMAC-SHA-256` | Keyed deterministic duplicate detection inside a session without plain hashing low-entropy PII | `HMAC_SECRET_KEY`, separate from DB and separate from `VAULT_ENCRYPTION_KEY` |
| **API key storage** | Cryptographic hash (Argon2id or SHA-256 high-entropy API key hash) | Verifying tenant API credentials without storing plaintext secrets | Never stored in plaintext |
| **Operator passwords** *(Phase 8)* | `Argon2id` | Dashboard user credential verification | Per-user salted hash in DB |
| **Transport security** | TLS 1.2+ / HTTPS | Encrypting API traffic and external Mistral calls outside local dev | Reverse proxy / self-hosted cert management |

### Additional Authenticated Data (AAD)

When encrypting a vault entry with `AES-256-GCM`, bind the ciphertext to its exact ownership context using AAD (e.g., `tenant_id|session_id|entity_type|token|key_version`). This prevents ciphertext relocation attacks across sessions or tenants even if someone gains write access to the database.

### Key Storage, Rotation, and Recovery (Self-Hosted)

Because DPDP Shield targets self-hosted Docker Compose deployments without AWS KMS:

- **Key placement:** Store active and prior decryption keys outside PostgreSQL and outside source control (e.g., `.env` for local development; host-mounted secret files with `0400`/`0600` permissions in production self-hosted setups).
- **Startup validation:** Validate key presence and decoded byte length at startup. Never auto-generate production keys at runtime.
- **No environment reuse:** Development, staging, and production environments must use distinct keys.
- **Key versioning:** Every `token_vault` row records `encryption_key_version` (and optionally `hmac_key_version` for lookup compatibility). Never store key material in database tables.
- **Rotation procedure:**
  1. Provision a new key version (e.g., `v2`) alongside `v1`.
  2. Configure `v2` for new encryptions while retaining `v1` for decrypting existing active sessions.
  3. Optionally run a background re-encryption job for active non-expired sessions.
  4. Retire `v1` once all sessions encrypted under `v1` have expired, rotated, or been erased.
- **Backup & recovery:** Back up database dumps and key material **separately** with restricted access and encrypted storage. Losing the encryption key renders existing vault entries unrecoverable (cryptographic erasure). Test restore procedures periodically before production use.
- **Future envelope encryption:** Per-tenant or per-session Data Encryption Keys (DEKs) wrapped by a Key Encryption Key (KEK) may be adopted to simplify cryptographic erasure and tenant key rotation.

---

## 7. Storage Architecture and Data Ownership

### Data Flow Diagram

```mermaid
flowchart LR
    subgraph Inbound["Inbound Request Data"]
        REQ["Prompt + History + Tool Outputs"]
    end

    subgraph Processing["In-Memory Gateway Pipeline"]
        DETECT["Detected Entities\n(offsets, type, confidence)"]
        SANITIZED["Sanitized Payload\n(tokens / masks / redactions)"]
        META["Safe Audit Metadata\n(no raw PII)"]
    end

    subgraph Stores["Self-Hosted Data Stores"]
        PG_CORE["PostgreSQL: Core\n(tenants, api_keys, users,\nsessions, policies)"]
        PG_VAULT["PostgreSQL: Token Vault\n(AES-256-GCM ciphertext,\nHMAC fingerprint, key_version)"]
        PG_AUDIT["PostgreSQL: Audit & Detections\n(types, actions, policy version)"]
        PG_ERASURE["PostgreSQL: Erasure State\n(requests, tasks, manifests)"]
        REDIS["Redis\n(ephemeral cache, rate limits,\nCelery broker/results)"]
        QDRANT["Qdrant (Phase 7)\n(sanitized embeddings + tenant metadata)"]
        LOCAL_OBJ["Local Object Storage\n(source docs when enabled)"]
    end

    subgraph External["External Boundary"]
        MISTRAL["Mistral AI API"]
    end

    REQ --> DETECT
    DETECT -->|"TOKENIZE only"| PG_VAULT
    DETECT --> SANITIZED
    DETECT --> META
    META --> PG_AUDIT
    SANITIZED -->|"HTTPS/TLS"| MISTRAL
    PG_CORE --- PG_VAULT
    PG_ERASURE -->|"Coordinates Deletion"| PG_VAULT
    PG_ERASURE -->|"Coordinates Deletion"| REDIS
    PG_ERASURE -->|"Coordinates Deletion"| QDRANT
    PG_ERASURE -->|"Coordinates Deletion"| LOCAL_OBJ
```

### Data Ownership and Classification

| Store | Data Stored | Contains Raw/Reversible PII? | Primary Owner Module |
| :--- | :--- | :--- | :--- |
| **PostgreSQL (Core)** | Tenants, API key metadata, user refs, sessions, versioned policies | Subject references (`external_user_ref`) if supplied; otherwise pseudonymous metadata | `api/`, `session/`, `privacy/` |
| **PostgreSQL (`token_vault`)** | Encrypted original entity values, nonces, key version, token | **Yes (encrypted reversible PII)** | `vault/` |
| **PostgreSQL (`session_entities`)** | Token label, entity type, HMAC fingerprint, confidence, occurrence count | Indirectly pseudonymous; keyed HMAC fingerprint only | `session/` |
| **PostgreSQL (`pii_detections`, `audit_events`)** | Request ID, tenant ID, protected session ref, entity types, actions, policy version, latency | **No** (strictly prohibited) | `audit/` |
| **PostgreSQL (`erasure_requests`, `erasure_tasks`)** | Erasure workflow state, backend outcomes, verification results, legal-hold reason | No raw PII; reference IDs only | `erasure/` |
| **Redis** | Rate-limit counters, short-lived state, Celery broker queue & task results | Avoid raw PII; treat as ephemeral sensitive data store with TTLs | `core/`, `erasure/` |
| **Qdrant** *(Phase 7)* | Embeddings generated from sanitized content + tenant/owner/doc metadata | Must not contain raw prohibited PII | `rag/` |
| **Local Object Storage** *(when needed)* | Uploaded documents pending or post-ingestion | Potentially yes until sanitized/deleted | `rag/` |

### Conversation History Responsibility

The gateway must inspect **full conversation history** (prior user turns, assistant messages, tool outputs, and retrieved passages), not just the latest prompt.

- **Default contract:** The integrating client supplies conversation history on each request. DPDP Shield inspects and sanitizes the full supplied history in memory without persisting raw prompt text.
- **If DPDP Shield ever stores history** in a future feature, that store immediately becomes a personal-data store requiring explicit encryption, retention TTLs, access control, and erasure integration.

---

## 8. External Mistral Integration Boundary

Mistral AI is the initial external LLM provider (`DEFAULT_LLM_PROVIDER=mistral`, configurable `DEFAULT_LLM_MODEL`, e.g., `mistral-small-latest`).

### Boundary Guarantees

1. **Sanitization before egress:** All detection, policy evaluation, masking/redaction/tokenization, and final outbound scanning occur strictly inside the self-hosted perimeter before calling Mistral.
2. **Untrusted egress/ingress:** Mistral is treated as an external third-party processor. Only the minimum sanitized payload is sent; vault mappings and raw secrets never cross this boundary.
3. **Provider output is untrusted:** Responses, structured JSON outputs, and tool arguments returned by Mistral are scanned before being returned to the caller.
4. **Adapter isolation:** All provider-specific HTTP calls, headers, timeouts, bounded retries, and error mapping live behind the adapter interface in `gateway/providers/`.
5. **No LLM policy authority:** Mistral is never asked to decide whether data is safe to transmit or whether an erasure/policy action should apply.

### Explicit Third-Party Limitations

Requests sent to Mistral **leave the self-hosted environment**. DPDP Shield cannot guarantee deletion from Mistral's internal logs, backups, safety-review caches, or infrastructure. Organisations deploying DPDP Shield must separately review Mistral's data processing agreement (DPA), retention policy, regional residency options, and contractual terms. A fully local inference option (such as Ollama) is explicitly out of scope for the initial release but may be evaluated later.

---

## 9. Retention and Erasure Lifecycle

### Session & Data Retention

- Every `privacy_session` has an explicit `expires_at` timestamp and lifecycle `status`.
- Expired sessions are immediately ineligible for completion requests or vault lookups.
- Cleanup tasks purge expired `token_vault` entries and short-lived Redis state according to tenant retention settings.
- Audit metadata may be retained longer than vault contents under an organisation's documented retention policy because audit events do not contain raw PII.

### Erasure State Machine

```mermaid
stateDiagram-v2
    [*] --> pending: Erasure request received & authenticated
    pending --> authorized: Requester / controller authority verified
    pending --> rejected: Unauthorized request
    authorized --> legal_hold: Applicable retention requirement or legal hold
    authorized --> in_progress: Manifest & idempotent backend tasks created
    in_progress --> completed: All required backend tasks deleted & verified
    in_progress --> partial_failure: One or more tasks failed after bounded retries
    partial_failure --> in_progress: Retry / manual recovery triggered
    legal_hold --> in_progress: Hold lifted & re-evaluated
    completed --> [*]
    rejected --> [*]
```

### Erasure Guarantees and Limitations

- **Idempotency:** Duplicate erasure requests or redelivered Celery tasks produce deterministic, safe no-ops after completion.
- **Verification:** Each backend adapter (`PostgreSQL`, `Redis`, `Qdrant` in Phase 7, local object storage when introduced) reports `pending`, `in_progress`, `completed`, `failed`, or `retained_with_reason`.
- **Honest reporting:** DPDP Shield **never** marks an erasure request `completed` while any required backend task remains pending, failed, or unverified.
- **Third-party caveat:** Erasure reports explicitly note that deletion applies only to integrated self-hosted backends and does not certify erasure inside external LLM providers or immutable offline backups until those backups rotate out.

---

## 10. Self-Hosted Docker Compose Deployment Architecture

DPDP Shield deploys entirely via **Docker Compose** on a local developer machine or self-hosted Linux/Windows server. There are **no** AWS, S3, KMS, ECS, RDS, or ElastiCache dependencies.

### Phased Container Topology

| Service | Introduced In | Port (Internal / Local) | Persistence | Notes |
| :--- | :--- | :--- | :--- | :--- |
| `backend` (FastAPI) | Phase 1 | `8000` | Stateless | Modular monolith API; secrets loaded via `.env` / secret mounts |
| `postgres` (PostgreSQL) | Phase 1 | `5432` (internal) | Named Docker volume | Persistent relational state + encrypted `token_vault` |
| `redis` (Redis) | Phase 1 | `6379` (internal) | Ephemeral / volume if queue durability needed | DB `0`: cache/state; DB `1`: Celery broker; DB `2`: Celery results |
| `celery-worker` | Phase 6 | None | Stateless | Idempotent erasure, cleanup, and retention tasks |
| `qdrant` (Qdrant) | Phase 7 | `6333` (internal) | Named Docker volume | Tenant-scoped sanitized vector storage |
| `frontend` (Next.js) | Phase 8 | `3000` | Stateless | Admin dashboard |
| `prometheus` & `grafana` | Phase 5/8 | Internal / restricted | Named Docker volume | Low-cardinality operational metrics and dashboards |

### Deployment Hardening Baseline

- Keep `.env` out of Git; commit `.env.example` with placeholders only.
- Isolate internal services (`postgres`, `redis`, `qdrant`) on a private Docker network; do not expose database or cache ports publicly.
- Terminate TLS at a reverse proxy (e.g., Nginx/Caddy) for any remote self-hosted deployment.
- Persist database and vector data in named Docker volumes with scheduled encrypted backups tested for restore.
- Restrict administrative interfaces (Grafana, Qdrant UI, dashboard) via authentication and network controls.

---

## Cross-References

- Threat analysis and STRIDE mitigations: [`threat-model.md`](threat-model.md)
- Schema, composite constraints, and ER diagram: [`database-design.md`](database-design.md)
- Planned API contracts: [`api-reference.md`](api-reference.md)
- Architectural Decision Records: [`adr/`](adr/README.md)
