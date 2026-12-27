# DPDP Shield — AI Privacy Gateway

**Status:** Phase 4 Implemented & Verified
**Modules:** `backend/app/gateway/`
**Endpoint:** `POST /v1/chat/completions` (`gateway:invoke` scope required)

## Architecture
The gateway orchestrator (`AIGatewayOrchestrator`) coordinates existing Phase 2 (`DetectionEngine`) and Phase 3 (`SessionPrivacyManager`) subsystems without duplicating detection or tokenization:

1. **Authentication** (`deps.py`) — resolves authoritative `tenant_id` from Bearer API key.
2. **Session authorization** (`isolation.py`) — verifies `(tenant_id, user_id, session_id)`, `active` status, and expiry.
3. **Request validation & normalization** (`normalizer.py`) — validates message roles, counts, payload bounds, structured text parts, and tool calls.
4. **Full history detection & tokenization** — runs Phase 2 detection + Phase 3 `SessionPrivacyManager.tokenize_text()` across **every** message (`system`, `user`, `assistant`, `tool`) and supported `tool_calls[*].function.arguments`.
5. **Final outbound inspection** (`outbound_inspector.py`) — verifies zero known original values and zero residual structured identifiers remain before egress.
6. **Provider adapter** (`providers/mistral.py`) — sends only the sanitized payload to Mistral AI via async HTTPX with configurable timeouts and bounded retries.
7. **Response scanning** (`response_scanner.py`) — scans untrusted assistant text and tool arguments; redacts or blocks per `RESPONSE_PII_ACTION`.
8. **Privacy-safe audit log** — emits request ID, tenant/session refs, provider/model, entity types, count, outcome, error category, and latency only.

## Fail-Closed Guarantees
Any failure in session authorization, vault configuration, detection, sanitization, or outbound inspection aborts the request (`503` / `422` / `403` / `404`) **before** Mistral is contacted.
