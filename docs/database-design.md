# DPDP Shield — Database Design

**Status:** Phase 0 Baseline (Schema Design Complete; No Alembic Migrations Implemented Yet)
**Source of Truth:** [`plan (3).md`](../plan%20(3).md)
**Database Engine:** PostgreSQL (via SQLAlchemy 2.x + Alembic)

> **Core Invariant:** Never store plaintext PII in ordinary detection (`pii_detections`) or audit (`audit_events`) tables. Never store encryption keys or HMAC secret keys in database tables.

---

## 1. Initial Entities and Responsibilities

| Table | Responsibility | Tenant-Scoped? | Session-Scoped? | Stores Reversible PII? |
| :--- | :--- | :--- | :--- | :--- |
| `organizations` | Tenant records (root ownership boundary) | Root (`id`) | No | No |
| `api_keys` | Hashed API key metadata, scopes, expiry, and revocation | Yes (`tenant_id`) | No | No |
| `users` | Tenant-scoped application subject references | Yes (`tenant_id`) | No | Reference ID only (`external_user_ref`) |
| `privacy_sessions` | Bounded conversation/workflow owner, status, and expiry | Yes (`tenant_id`) | Root (`id`) | No |
| `session_entities` | Pseudonymous entity registry (`token`, type, HMAC fingerprint, metadata) | Yes (`tenant_id`) | Yes (`session_id`) | Keyed HMAC fingerprint only |
| `token_vault` | AES-256-GCM encrypted original values, nonce, AAD-bound scope, key version | Yes (`tenant_id`) | Yes (`session_id`) | **Yes (encrypted)** |
| `privacy_policies` | Versioned privacy policy rules per tenant | Yes (`tenant_id`) | No | No |
| `pii_detections` | Detection metadata per request (entity type, confidence, action) | Yes (`tenant_id`) | Optional (`session_id`) | **No** |
| `audit_events` | Privacy-safe append-only event log (outcome, policy version, latency) | Yes (`tenant_id`) | Optional (`session_id`) | **No** |
| `erasure_requests` | Distributed erasure request lifecycle, authority, legal-hold status | Yes (`tenant_id`) | Optional (`session_id`) | No |
| `erasure_tasks` | Per-backend idempotent erasure tasks, retries, and verification status | Yes (`tenant_id`) | No | No |

---

## 2. Mermaid Entity-Relationship Diagram

```mermaid
erDiagram
    organizations ||--o{ api_keys : "owns"
    organizations ||--o{ users : "owns"
    organizations ||--o{ privacy_policies : "defines"
    organizations ||--o{ privacy_sessions : "owns"
    organizations ||--o{ pii_detections : "records"
    organizations ||--o{ audit_events : "records"
    organizations ||--o{ erasure_requests : "owns"

    users ||--o{ privacy_sessions : "subject_of"
    users ||--o{ erasure_requests : "target_of"

    privacy_policies ||--o{ privacy_sessions : "default_policy"
    privacy_policies ||--o{ audit_events : "enforced_by"

    privacy_sessions ||--o{ session_entities : "contains"
    session_entities ||--o| token_vault : "maps_to_encrypted"
    privacy_sessions ||--o{ pii_detections : "scoped_to"
    privacy_sessions ||--o{ audit_events : "referenced_by"

    erasure_requests ||--o{ erasure_tasks : "dispatches"

    organizations {
        uuid id PK
        varchar name
        varchar slug UK
        varchar status "active | suspended | offboarding"
        timestamptz created_at
        timestamptz updated_at
    }

    api_keys {
        uuid id PK
        uuid tenant_id FK
        varchar key_prefix
        varchar key_hash UK
        varchar label
        jsonb scopes
        varchar status "active | revoked | expired"
        timestamptz expires_at
        timestamptz last_used_at
        timestamptz created_at
        timestamptz revoked_at
    }

    users {
        uuid id PK
        uuid tenant_id FK
        varchar external_user_ref
        varchar status "active | erasing | erased"
        timestamptz created_at
        timestamptz updated_at
    }

    privacy_policies {
        uuid id PK
        uuid tenant_id FK
        varchar name
        int version
        varchar status "draft | active | archived"
        jsonb rules
        varchar default_action "ALLOW | MASK | REDACT | TOKENIZE | BLOCK | REVIEW"
        timestamptz created_at
        timestamptz updated_at
    }

    privacy_sessions {
        uuid id PK
        uuid tenant_id FK
        uuid user_id FK
        uuid policy_id FK "nullable"
        varchar external_session_ref "nullable"
        varchar status "active | closed | expired | erasing | erased"
        timestamptz expires_at
        timestamptz closed_at "nullable"
        timestamptz created_at
        timestamptz updated_at
    }

    session_entities {
        uuid id PK
        uuid tenant_id FK
        uuid session_id FK
        varchar entity_type
        varchar token
        bytea entity_fingerprint "HMAC-SHA-256"
        varchar hmac_key_version
        real confidence
        int occurrence_count
        jsonb relationships "safe pseudonymous refs only"
        timestamptz first_seen_at
        timestamptz last_seen_at
    }

    token_vault {
        uuid id PK
        uuid tenant_id FK
        uuid session_id FK
        uuid session_entity_id FK "UK within tenant+session"
        varchar entity_type
        varchar token
        bytea ciphertext "AES-256-GCM encrypted"
        bytea nonce "unique 96-bit nonce"
        varchar encryption_key_version
        varchar status "active | expired | erased"
        timestamptz expires_at
        timestamptz erased_at "nullable"
        timestamptz created_at
    }

    pii_detections {
        uuid id PK
        uuid tenant_id FK
        uuid session_id FK "nullable"
        varchar request_id
        varchar direction "inbound | outbound | response | rag"
        varchar entity_type
        real confidence
        varchar recognizer_source
        varchar action_taken "ALLOW | MASK | REDACT | TOKENIZE | BLOCK | REVIEW"
        int span_count
        timestamptz created_at
    }

    audit_events {
        uuid id PK
        uuid tenant_id FK
        uuid session_id FK "nullable"
        uuid policy_id FK "nullable"
        int policy_version "nullable"
        varchar request_id
        varchar event_type
        varchar provider "nullable"
        varchar model "nullable"
        jsonb entity_types_summary
        jsonb actions_summary
        varchar outcome "allowed | sanitized | blocked | error | erased | denied"
        varchar error_category "nullable"
        int latency_ms "nullable"
        timestamptz created_at
    }

    erasure_requests {
        uuid id PK
        uuid tenant_id FK
        uuid target_user_id FK "nullable"
        uuid target_session_id FK "nullable"
        varchar scope_type "session | user | document | tenant"
        varchar requested_by
        varchar status "pending | authorized | legal_hold | in_progress | completed | partial_failure | rejected"
        text retention_reason "nullable"
        jsonb manifest
        timestamptz created_at
        timestamptz updated_at
        timestamptz completed_at "nullable"
    }

    erasure_tasks {
        uuid id PK
        uuid tenant_id FK
        uuid erasure_request_id FK
        varchar backend "postgresql | redis | qdrant | local_object_storage"
        varchar idempotency_key UK
        varchar status "pending | in_progress | completed | failed | retained_with_reason"
        int attempt_count
        int max_attempts
        varchar verification_status "unverified | verified | failed"
        text last_error_code "safe error category only"
        timestamptz next_retry_at "nullable"
        timestamptz created_at
        timestamptz updated_at
        timestamptz completed_at "nullable"
    }
```

---

## 3. Detailed Table Definitions & Isolation Constraints

### 3.1 `organizations`
- **PK:** `id` (`UUID`).
- **Unique:** `slug`.
- **Notes:** Root tenant entity. `tenant_id` in all child tables references `organizations.id`.

### 3.2 `api_keys`
- **PK:** `id` (`UUID`).
- **FK:** `(tenant_id)` → `organizations(id)`.
- **Unique:** `key_hash`.
- **Notes:** `key_prefix` (e.g., first few non-secret chars) supports operator identification without exposing credentials. `key_hash` stores the cryptographic hash of the secret API key.

### 3.3 `users`
- **PK:** `id` (`UUID`).
- **Composite Unique (for FK anchoring):** `(tenant_id, id)` and `(tenant_id, external_user_ref)`.
- **FK:** `(tenant_id)` → `organizations(id)`.
- **Notes:** Stores only the minimal application-level subject reference supplied by the integrating app.

### 3.4 `privacy_policies`
- **PK:** `id` (`UUID`).
- **Composite Unique:** `(tenant_id, id)` and `(tenant_id, name, version)`.
- **FK:** `(tenant_id)` → `organizations(id)`.
- **Notes:** `rules` JSONB defines deterministic per-entity-type thresholds, purposes, destinations, and actions (`ALLOW`, `MASK`, `REDACT`, `TOKENIZE`, `BLOCK`, `REVIEW`). Every enforcement decision references both `policy_id` and `policy_version`.

### 3.5 `privacy_sessions`
- **PK:** `id` (`UUID`).
- **Composite Unique (for FK anchoring):** `(tenant_id, id)`.
- **Composite FK:** `(tenant_id, user_id)` → `users(tenant_id, id)`.
- **Composite FK (nullable):** `(tenant_id, policy_id)` → `privacy_policies(tenant_id, id)`.
- **Check constraint:** `expires_at > created_at`.
- **Notes:** Prevents cross-tenant user or policy references at the database layer.

### 3.6 `session_entities`
- **PK:** `id` (`UUID`).
- **Composite Unique (for FK anchoring):** `(tenant_id, session_id, id)`.
- **Composite Unique (deduplication & concurrency safety):** `(tenant_id, session_id, entity_type, entity_fingerprint, hmac_key_version)`.
- **Composite Unique (token uniqueness in session):** `(tenant_id, session_id, token)`.
- **Composite FK:** `(tenant_id, session_id)` → `privacy_sessions(tenant_id, id)`.
- **Notes:** Stores pseudonymous metadata only. `entity_fingerprint` is a keyed `HMAC-SHA-256` digest of the normalized value—never a plain hash and never plaintext.

### 3.7 `token_vault`
- **PK:** `id` (`UUID`).
- **Composite Unique:** `(tenant_id, session_id, session_entity_id)` and `(tenant_id, session_id, token)`.
- **Composite FK:** `(tenant_id, session_id, session_entity_id)` → `session_entities(tenant_id, session_id, id)`.
- **Notes:**
  - `ciphertext` stores the `AES-256-GCM` ciphertext and authentication tag.
  - `nonce` stores a unique 96-bit nonce per encryption operation.
  - AAD (Additional Authenticated Data) used during encryption/decryption binds `tenant_id|session_id|entity_type|token|encryption_key_version` so ciphertext cannot be transplanted across sessions or tenants.
  - `encryption_key_version` references an external key identifier (never the key material itself).
  - When erased, `ciphertext` and `nonce` are cleared/deleted (or row removed) and `status` / `erased_at` updated according to retention policy.

### 3.8 `pii_detections`
- **PK:** `id` (`UUID`).
- **FK:** `(tenant_id)` → `organizations(id)`.
- **Composite FK (nullable):** `(tenant_id, session_id)` → `privacy_sessions(tenant_id, id)`.
- **Notes:** Records **only** safe detection metadata (`entity_type`, `confidence`, `recognizer_source`, `action_taken`, `span_count`). **Prohibited:** raw matched text, surrounding snippets, or plaintext offsets tied to stored content.

### 3.9 `audit_events`
- **PK:** `id` (`UUID`).
- **FK:** `(tenant_id)` → `organizations(id)`.
- **Composite FK (nullable):** `(tenant_id, session_id)` → `privacy_sessions(tenant_id, id)`.
- **Composite FK (nullable):** `(tenant_id, policy_id)` → `privacy_policies(tenant_id, id)`.
- **Notes:** Application treats `audit_events` as append-only. **Prohibited:** raw prompts, raw completions, original identifiers, vault contents, unredacted provider payloads, or authorization headers.

### 3.10 `erasure_requests`
- **PK:** `id` (`UUID`).
- **Composite Unique (for FK anchoring):** `(tenant_id, id)`.
- **FK:** `(tenant_id)` → `organizations(id)`.
- **Composite FK (nullable):** `(tenant_id, target_user_id)` → `users(tenant_id, id)`.
- **Composite FK (nullable):** `(tenant_id, target_session_id)` → `privacy_sessions(tenant_id, id)`.
- **Notes:** `manifest` captures which backends and logical references are in scope for erasure (without storing raw PII).

### 3.11 `erasure_tasks`
- **PK:** `id` (`UUID`).
- **Unique:** `idempotency_key`.
- **Composite FK:** `(tenant_id, erasure_request_id)` → `erasure_requests(tenant_id, id)`.
- **Notes:** Tracks each backend adapter independently. `last_error_code` stores safe error categories only (never raw payloads or credentials).

---

## 4. Recommended Indexes

| Table | Index | Purpose |
| :--- | :--- | :--- |
| `api_keys` | `(tenant_id, status)` | Fast lookup/audit of active tenant credentials |
| `privacy_sessions` | `(tenant_id, user_id, status)`, `(status, expires_at)` | Ownership checks and expiry cleanup sweeps |
| `session_entities` | `(tenant_id, session_id, entity_type, entity_fingerprint, hmac_key_version)` *(UNIQUE)* | Concurrent-safe token resolution |
| `token_vault` | `(status, expires_at)`, `(encryption_key_version, status)` | Retention cleanup and key rotation sweeps |
| `privacy_policies` | `(tenant_id, status, version DESC)` | Resolve active tenant policy version |
| `pii_detections` | `(tenant_id, created_at DESC)`, `(tenant_id, request_id)` | Detection stats and request correlation |
| `audit_events` | `(tenant_id, created_at DESC)`, `(tenant_id, request_id)`, `(tenant_id, session_id, created_at DESC)` | Audit query pagination and correlation |
| `erasure_requests` | `(tenant_id, status, created_at DESC)` | Erasure Center monitoring |
| `erasure_tasks` | `(status, next_retry_at)` | Celery retry scheduling |

---

## 5. Defense in Depth: Row-Level Security (RLS)

Composite foreign keys guarantee cross-tenant referential integrity at write time. In Phase 1+/Phase 3, PostgreSQL Row-Level Security (RLS) should be evaluated as an additional defense-in-depth layer on tenant-owned tables (`users`, `privacy_sessions`, `session_entities`, `token_vault`, `privacy_policies`, `pii_detections`, `audit_events`, `erasure_requests`, `erasure_tasks`), setting `app.current_tenant_id` inside each DB transaction. **RLS never replaces application-layer authentication and authorization.**

---

## 6. Retention & Erasure States Summary

- **`privacy_sessions.status`:** `active` → `closed` / `expired` → `erasing` → `erased`
- **`token_vault.status`:** `active` → `expired` → `erased`
- **`erasure_requests.status`:** `pending` → `authorized` (or `rejected`) → `legal_hold` (if applicable) → `in_progress` → `completed` (or `partial_failure`)
- **`erasure_tasks.status`:** `pending` → `in_progress` → `completed` / `failed` / `retained_with_reason`

**Key Rule:** An `erasure_request` may transition to `completed` **only** when every required `erasure_task` has `status = 'completed'` and `verification_status = 'verified'` (or explicitly justified `retained_with_reason` when mandated by legal hold/retention rules).
