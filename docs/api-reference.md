# DPDP Shield — API Reference (Planned Contracts)

**Status:** Phase 0 Contract Draft
**Source of Truth:** [`plan (3).md`](../plan%20(3).md)
**Base Path:** `/v1`

> **Implementation Status Notice:** As of **Phase 1**, `/v1/health` and `/v1/sessions` (`POST`, `GET`, `DELETE` for session close) are **`IMPLEMENTED`**. All other endpoints below remain **`PLANNED`** for Phases 2–6.

---

## 1. Global Conventions

### Authentication
- All endpoints except `/v1/health` (and restricted `/v1/metrics`) require a valid **tenant-scoped API key** passed via `Authorization: Bearer <api_key>` (or equivalent documented header).
- `tenant_id` is **always** derived from the authenticated credential—never trusted from client-supplied request bodies.
- Do **not** log `Authorization` headers or API key values.

### Common Error Envelope
```json
{
  "error": {
    "code": "string",
    "message": "string (safe, no raw PII)",
    "request_id": "string"
  }
}
```

### Standard HTTP Status Codes
- `200 OK` / `201 Created` / `202 Accepted`
- `400 Bad Request` — malformed JSON or invalid parameters
- `401 Unauthorized` — missing, invalid, expired, or revoked API key
- `403 Forbidden` — authenticated but lacking scope, ownership, or blocked by policy
- `404 Not Found` — resource not found (used where hiding cross-tenant existence)
- `409 Conflict` — invalid lifecycle state transition (e.g., closed/erasing session)
- `410 Gone` — session has expired or been erased
- `422 Unprocessable Entity` — validation error or policy block (when configured)
- `429 Too Many Requests` — tenant rate limit exceeded
- `502 Bad Gateway` — external provider failure (after safe error mapping)
- `503 Service Unavailable` — mandatory privacy inspection/detection failed (**fail closed**)

### Detokenization Endpoint Policy
Detokenization is strictly an **internal, narrowly authorized backend operation**. No general-purpose public detokenization endpoint is planned for the initial release.

---

## 2. Endpoint Status Matrix

| Endpoint | Method | Status | Target Phase | Auth Required |
| :--- | :--- | :--- | :--- | :--- |
| `/v1/health` | `GET` | **IMPLEMENTED** | Phase 1 | No (public liveness) |
| `/v1/sessions` | `POST` | **IMPLEMENTED** | Phase 1 | Yes (`sessions:write`) |
| `/v1/sessions/{session_id}` | `GET` | **IMPLEMENTED** | Phase 1 | Yes (`sessions:read`) |
| `/v1/sessions/{session_id}` | `DELETE` | **IMPLEMENTED** (close; erasure deferred) | Phase 1 / 6 | Yes (`sessions:delete`) |
| `/v1/detect` | `POST` | **IMPLEMENTED** | Phase 2 | Yes (`pii:detect`) |
| `/v1/mask` | `POST` | **PLANNED** | Phase 2 / 3 | Yes (`pii:mask`) |
| `/v1/chat/completions` | `POST` | **IMPLEMENTED** | Phase 4 | Yes (`gateway:invoke`) |
| `/v1/policies` | `GET` | **IMPLEMENTED** | Phase 5 | Yes (`policies:read`) |
| `/v1/policies` | `POST` | **IMPLEMENTED** | Phase 5 | Yes (`policies:write`) |
| `/v1/policies/{policy_id}` | `GET`/`PATCH` | **IMPLEMENTED** | Phase 5 | Yes (`policies:read`/`write`) |
| `/v1/policies/{policy_id}/versions` | `GET` | **IMPLEMENTED** | Phase 5 | Yes (`policies:read`) |
| `/v1/policies/{policy_id}/activate` | `POST` | **IMPLEMENTED** | Phase 5 | Yes (`policies:write`) |
| `/v1/policies/{policy_id}/deactivate` | `POST` | **IMPLEMENTED** | Phase 5 | Yes (`policies:write`) |
| `/v1/audit/events` | `GET` | **IMPLEMENTED** | Phase 5 | Yes (`audit:read`) |
| `/v1/audit/events/{event_id}` | `GET` | **IMPLEMENTED** | Phase 5 | Yes (`audit:read`) |
| `/v1/audit/requests/{request_id}` | `GET` | **IMPLEMENTED** | Phase 5 | Yes (`audit:read`) |
| `/v1/providers/{provider_name}/governance` | `GET`/`PATCH` | **IMPLEMENTED** | Phase 5 | Yes (`providers:read`/`write`) |
| `/v1/providers/{provider_name}/verify` | `POST` | **IMPLEMENTED** | Phase 5 | Yes (`providers:write`) |
| `/v1/erasure` | `POST`/`GET` | **IMPLEMENTED** | Phase 6 | Yes (`erasure:write`/`read`) |
| `/v1/erasure/{request_id}` | `GET` | **IMPLEMENTED** | Phase 6 | Yes (`erasure:read`) |
| `/v1/erasure/{request_id}/manifest` | `GET` | **IMPLEMENTED** | Phase 6 | Yes (`erasure:read`) |
| `/v1/erasure/{request_id}/tasks` | `GET` | **IMPLEMENTED** | Phase 6 | Yes (`erasure:read`) |
| `/v1/erasure/{request_id}/retry` | `POST` | **IMPLEMENTED** | Phase 6 | Yes (`erasure:write`) |
| `/v1/metrics` | `GET` | **IMPLEMENTED** | Phase 5 | Internal / restricted network |

---

## 3. Detailed Endpoint Contracts

### 3.1 `GET /v1/health` *(PLANNED — Phase 1)*
- **Purpose:** Liveness and basic readiness check for the gateway and core dependencies (PostgreSQL, Redis).
- **Authentication:** None.
- **Authorization:** Public (returns no secrets, no tenant data, no internal topology credentials).
- **Response (`200 OK`):**
  ```json
  {
    "status": "ok",
    "service": "dpdp-shield",
    "dependencies": {
      "database": "ok",
      "redis": "ok"
    }
  }
  ```
- **Errors:** `503 Service Unavailable` if a mandatory dependency is unreachable.

---

### 3.2 `POST /v1/sessions` *(PLANNED — Phase 1)*
- **Purpose:** Create a new isolated, bounded privacy session for a tenant-scoped user.
- **Authentication:** Bearer API key.
- **Authorization:** Requires `sessions:write` scope. `tenant_id` derived from API key.
- **Request Schema:**
  ```json
  {
    "user_id": "string (required, tenant-scoped external_user_ref)",
    "external_session_ref": "string (optional)",
    "policy_id": "uuid (optional, must belong to same tenant)",
    "ttl_seconds": "integer (optional, bounded min/max default)"
  }
  ```
- **Response (`201 Created`):**
  ```json
  {
    "session_id": "uuid",
    "user_id": "string",
    "status": "active",
    "policy_id": "uuid | null",
    "expires_at": "ISO-8601 timestamp",
    "created_at": "ISO-8601 timestamp"
  }
  ```
- **Validation Rules:** `user_id` non-empty and within length bounds; `ttl_seconds` positive and capped at configured maximum; `policy_id` (if supplied) must belong to authenticated tenant.
- **Errors:** `400`, `401`, `403`, `404` (invalid `policy_id`), `422`, `429`.

---

### 3.3 `GET /v1/sessions/{session_id}` *(PLANNED — Phase 1)*
- **Purpose:** Read safe metadata for an authorized session (never returns plaintext vault mappings).
- **Authentication:** Bearer API key.
- **Authorization:** Requires `sessions:read` scope; caller must own `(tenant_id, session_id)` (and match `user_id` when user-scoped).
- **Response (`200 OK`):**
  ```json
  {
    "session_id": "uuid",
    "user_id": "string",
    "status": "active | closed | expired | erasing | erased",
    "policy_id": "uuid | null",
    "expires_at": "ISO-8601 timestamp",
    "entity_summary": {
      "count": 0,
      "types": []
    },
    "created_at": "ISO-8601 timestamp"
  }
  ```
- **Errors:** `401`, `403`, `404`, `429`.

---

### 3.4 `DELETE /v1/sessions/{session_id}` *(PLANNED — Phase 1 / Phase 6)*
- **Purpose:** Close an active session and/or initiate session erasure of its vault mappings and ephemeral state.
- **Authentication:** Bearer API key.
- **Authorization:** Requires `sessions:delete` scope; verified `(tenant_id, session_id)` ownership.
- **Response (`202 Accepted`):**
  ```json
  {
    "session_id": "uuid",
    "status": "closed | erasing",
    "erasure_request_id": "uuid | null"
  }
  ```
- **Validation Rules:** Idempotent when session is already `erasing`/`erased`.
- **Errors:** `401`, `403`, `404`, `409`, `429`.

---

### 3.5 `POST /v1/detect` *(PLANNED — Phase 2)*
- **Purpose:** Detect structured and contextual Indian PII entities without invoking an external LLM or mutating a session vault.
- **Authentication:** Bearer API key.
- **Authorization:** Requires `pii:detect` scope.
- **Request Schema:**
  ```json
  {
    "text": "string (required, bounded size)",
    "language": "string (optional: en | hi | hinglish | auto)",
    "entity_types": ["string (optional filter)"]
  }
  ```
- **Response (`200 OK`):**
  ```json
  {
    "request_id": "string",
    "entities": [
      {
        "entity_type": "AADHAAR | PAN | PHONE | EMAIL | UPI | IFSC | BANK_ACCOUNT | PASSPORT | VOTER_ID | PIN_CODE | ADDRESS | PERSON | DOB | LOCATION",
        "start": 0,
        "end": 12,
        "confidence": 0.95,
        "recognizer_source": "regex_validator | presidio | spacy | transformer",
        "suggested_action": "ALLOW | MASK | REDACT | TOKENIZE | BLOCK | REVIEW"
      }
    ]
  }
  ```
- **Validation Rules:** Reject payloads exceeding configured max text size. Detection does **not** return or log stored copies of raw PII.
- **Errors:** `400`, `401`, `403`, `422`, `429`, `503` (detection engine unavailable — fail closed).

---

### 3.6 `POST /v1/mask` *(PLANNED — Phase 2 / Phase 3)*
- **Purpose:** Apply a tenant privacy policy (mask, redact, or session-scoped tokenize) to supplied text without invoking an external LLM.
- **Authentication:** Bearer API key.
- **Authorization:** Requires `pii:mask` scope. If `session_id` is supplied for `TOKENIZE`, caller must own `(tenant_id, user_id, session_id)`.
- **Request Schema:**
  ```json
  {
    "text": "string (required, bounded size)",
    "session_id": "uuid (optional, required if policy uses TOKENIZE)",
    "user_id": "string (required when session_id provided)",
    "policy_id": "uuid (optional, defaults to tenant active policy)",
    "purpose": "string (optional)"
  }
  ```
- **Response (`200 OK`):**
  ```json
  {
    "request_id": "string",
    "sanitized_text": "string",
    "policy_id": "uuid",
    "policy_version": 1,
    "applied_actions": [
      {
        "entity_type": "PERSON",
        "action": "TOKENIZE",
        "count": 1
      }
    ]
  }
  ```
- **Validation Rules:** Reject expired/closed/erased sessions; handle overlapping entity spans deterministically; fail closed if vault or policy evaluation fails.
- **Errors:** `400`, `401`, `403`, `404`, `410`, `422`, `429`, `503`.

---

### 3.7 `POST /v1/chat/completions` *(PLANNED — Phase 4)*
- **Purpose:** Privacy-protected LLM completion endpoint. Inspects full conversation history, tool payloads, and retrieved content; applies policy and session-scoped tokenization; performs final outbound inspection; calls Mistral via provider adapter; scans the response.
- **Authentication:** Bearer API key.
- **Authorization:** Requires `gateway:invoke` scope; verified `(tenant_id, user_id, session_id)` ownership.
- **Request Schema:**
  ```json
  {
    "session_id": "uuid (required)",
    "user_id": "string (required)",
    "messages": [
      {
        "role": "system | user | assistant | tool",
        "content": "string | structured content"
      }
    ],
    "tools": ["optional tool definitions"],
    "provider": "string (optional, default: mistral)",
    "model": "string (optional, configurable default e.g. mistral-small-latest)",
    "policy_id": "uuid (optional)",
    "purpose": "string (optional)"
  }
  ```
- **Response (`200 OK`):**
  ```json
  {
    "request_id": "string",
    "session_id": "uuid",
    "provider": "mistral",
    "model": "string",
    "message": {
      "role": "assistant",
      "content": "string (response-scanned)"
    },
    "privacy_metadata": {
      "policy_id": "uuid",
      "policy_version": 1,
      "outcome": "sanitized | allowed",
      "entities_detected": 3,
      "actions_summary": { "TOKENIZE": 2, "MASK": 1 },
      "response_scan_outcome": "clean | redacted"
    }
  }
  ```
- **Validation Rules:** Enforce message count, payload size, and timeout limits; reject inactive/expired/erased sessions; inspect **all** messages (not just the latest); never expose vault mappings to the provider; **fail closed** if detection, policy, sanitization, outbound check, or response scan fails.
- **Errors:** `400`, `401`, `403`, `404`, `409`, `410`, `422` (validation or policy `BLOCK`), `429`, `502` (provider error after bounded retry), `503` (mandatory privacy inspection failed — fail closed).

---

### 3.8 `GET /v1/policies` & `POST /v1/policies` *(PLANNED — Phase 5)*
- **Purpose:** List tenant privacy policies (`GET`) or create a new versioned policy (`POST`).
- **Authentication:** Bearer API key.
- **Authorization:** `policies:read` (`GET`) / `policies:write` (`POST`). Strictly scoped to caller's `tenant_id`.
- **`POST` Request Schema:**
  ```json
  {
    "name": "string (required)",
    "default_action": "ALLOW | MASK | REDACT | TOKENIZE | BLOCK | REVIEW",
    "rules": [
      {
        "entity_type": "string",
        "min_confidence": 0.7,
        "action": "TOKENIZE",
        "purpose": "string (optional)",
        "provider": "string (optional)"
      }
    ]
  }
  ```
- **Response:** `200 OK` (list for `GET`) / `201 Created` (policy record with `policy_id` and `version` for `POST`).
- **Validation Rules:** Actions must be strictly within the deterministic enum. Prompt text can never modify policies.
- **Errors:** `400`, `401`, `403`, `409`, `422`, `429`.

---

### 3.9 `PATCH /v1/policies/{policy_id}` *(PLANNED — Phase 5)*
- **Purpose:** Update policy metadata/status or publish a new version of an existing tenant policy.
- **Authentication:** Bearer API key.
- **Authorization:** `policies:write`; policy must belong to authenticated `tenant_id`.
- **Request Schema:** Partial update (`status`, `default_action`, `rules`). Policy updates must preserve historical version traceability for past audit records.
- **Response (`200 OK`):** Updated policy record (including new `version` if rules changed).
- **Errors:** `400`, `401`, `403`, `404`, `409`, `422`, `429`.

---

### 3.10 `GET /v1/audit/events` *(PLANNED — Phase 5)*
- **Purpose:** Query privacy-safe audit metadata for the authenticated tenant (no raw prompts, completions, original values, or auth headers).
- **Authentication:** Bearer API key.
- **Authorization:** `audit:read`; strictly filtered by `tenant_id`.
- **Query Parameters:** `session_id`, `request_id`, `outcome`, `from`, `to`, `limit` (capped), `cursor`.
- **Response (`200 OK`):**
  ```json
  {
    "items": [
      {
        "id": "uuid",
        "request_id": "string",
        "session_id": "uuid | null",
        "policy_id": "uuid | null",
        "policy_version": 1,
        "provider": "mistral",
        "model": "string",
        "entity_types_summary": { "AADHAAR": 1, "PERSON": 1 },
        "actions_summary": { "MASK": 1, "TOKENIZE": 1 },
        "outcome": "sanitized",
        "latency_ms": 42,
        "created_at": "ISO-8601 timestamp"
      }
    ],
    "next_cursor": "string | null"
  }
  ```
- **Errors:** `400`, `401`, `403`, `429`.

---

### 3.11 `POST /v1/erasure` & `GET /v1/erasure/{request_id}` *(PLANNED — Phase 6)*
- **Purpose:** Create an authenticated, tracked erasure workflow (`POST`) and inspect per-backend progress/verification (`GET`).
- **Authentication:** Bearer API key.
- **Authorization:** `erasure:write` (`POST`) / `erasure:read` (`GET`). Verified controller/requester authority scoped to `tenant_id`.
- **`POST` Request Schema:**
  ```json
  {
    "scope_type": "session | user | document | tenant",
    "target_id": "uuid | string (required)",
    "reason": "string (optional)"
  }
  ```
- **`POST` Response (`202 Accepted`):**
  ```json
  {
    "request_id": "uuid",
    "status": "pending | authorized | legal_hold | in_progress",
    "created_at": "ISO-8601 timestamp"
  }
  ```
- **`GET` Response (`200 OK`):**
  ```json
  {
    "request_id": "uuid",
    "scope_type": "session",
    "status": "completed | in_progress | partial_failure | legal_hold | rejected",
    "retention_reason": "string | null",
    "tasks": [
      {
        "backend": "postgresql | redis | qdrant | local_object_storage",
        "status": "completed | pending | in_progress | failed | retained_with_reason",
        "verification_status": "verified | unverified | failed",
        "attempt_count": 1
      }
    ],
    "third_party_notice": "Deletion applies to integrated self-hosted backends only and does not guarantee deletion from external LLM provider logs or backups.",
    "created_at": "ISO-8601 timestamp",
    "completed_at": "ISO-8601 timestamp | null"
  }
  ```
- **Validation Rules:** Duplicate requests are idempotent. Request never reports `completed` while required backend tasks remain pending, failed, or unverified.
- **Errors:** `400`, `401`, `403`, `404`, `409`, `422`, `429`.

---

### 3.12 `GET /v1/metrics` *(PLANNED — Phase 5)*
- **Purpose:** Expose Prometheus-compatible operational metrics (low-cardinality labels only).
- **Authentication / Access:** Restricted to internal Docker network / monitoring scraper (not exposed publicly).
- **Safety Rule:** No `user_id`, `session_id`, raw prompts, original PII, or vault contents in metric labels or values.
