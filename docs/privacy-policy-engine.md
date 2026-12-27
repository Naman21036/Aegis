# DPDP Shield — Privacy Policy Engine (Phase 5)

**Modules:** `app/privacy/policy_engine.py`, `app/services/policy_service.py`, `app/api/policies.py`
**Actions:** `ALLOW`, `MASK`, `REDACT`, `TOKENIZE`, `BLOCK`, `REVIEW`

- Deterministic rule evaluation using `(tenant_id, operation, provider, model, destination, data_classification, entity_type, confidence, detection_source)`. No LLM ever makes policy decisions.
- Conflict resolution: highest `priority` wins; ties break toward the most restrictive action (`BLOCK > REVIEW > REDACT > MASK > TOKENIZE > ALLOW`).
- Every update creates a new immutable row in `privacy_policy_versions` attributed to the authenticated actor (`api_key:<id>`).
- Gateway resolves active tenant policy automatically (creating `default-indian-pii-policy` if none exists) and fails closed if an explicitly referenced policy is inactive, missing, or cross-tenant.
- Endpoints: `GET/POST /v1/policies`, `GET/PATCH /v1/policies/{policy_id}`, `GET /v1/policies/{policy_id}/versions`, `POST /v1/policies/{policy_id}/activate`, `POST /v1/policies/{policy_id}/deactivate`.
