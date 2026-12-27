# DPDP Shield — Audit System (Phase 5)

**Modules:** `app/audit/service.py`, `app/models/audit.py`, `app/api/audit.py`

- `audit_events` stores immutable, append-only metadata only: `request_id`, `tenant_id`, `user_ref`, `session_id`, `policy_id`, `policy_version`, `provider`, `model`, `provider_config_version`, `operation`, `entity_types`, `entity_count`, `actions_summary`, `outcome`, `reason_category`, `execution_status`, `latency_ms`, `created_at`.
- Strictly prohibited: raw prompts, original PII, vault contents, keys, auth headers, and unredacted payloads.
- Endpoints: `GET /v1/audit/events` (pagination + outcome/policy/request/action/date filters), `GET /v1/audit/events/{event_id}`, `GET /v1/audit/requests/{request_id}`.
