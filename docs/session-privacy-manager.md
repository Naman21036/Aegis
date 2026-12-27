# DPDP Shield — Session Privacy Manager

**Status:** Phase 3 Implemented & Verified
**Modules:** `backend/app/session/` (`isolation.py`, `entity_registry.py`, `manager.py`)

## Responsibilities
1. **Ownership & Lifecycle Gate (`isolation.py`):** Every tokenization and detokenization operation verifies `(tenant_id, user_id, session_id)`, `status == 'active'`, and `expires_at > now()`. Expired sessions transition lazily to `expired` and return `410 Gone`.
2. **Scoped Token Registry (`entity_registry.py`):** Resolves or registers entities strictly inside the 5-tuple scope `(tenant_id, session_id, entity_type, entity_fingerprint, hmac_key_version)`. Never performs global cross-session or cross-tenant matching.
3. **Token Format:** Sequential non-identifying labels per `(tenant_id, session_id, entity_type)`, such as `PERSON_001`, `CITY_001` (`LOCATION` mapped to `CITY`), `AADHAAR_001`, `PAN_001`, `PHONE_001`.
4. **Normalization:** Conservative per-type normalization (`PHONE` strips `+91`/`91`/`0` + separators; `AADHAAR`/`BANK_ACCOUNT`/`PIN_CODE` keep ASCII digits; `PAN`/`IFSC`/`PASSPORT`/`VOTER_ID` uppercase; `EMAIL`/`UPI` lowercase; contextual entities collapse whitespace + casefold).
5. **Concurrency Safety:** Uses SQLAlchemy SAVEPOINTs (`begin_nested()`) backed by PostgreSQL unique constraints (`uq_session_entities_scoped_fingerprint`, `uq_session_entities_session_token`, `uq_token_vault_scope_entity`, `uq_token_vault_scope_token`). Parallel requests converge on a single token with zero orphaned rows.
6. **Cleanup:** `cleanup_session_mappings()` is idempotent — nulls out `ciphertext`/`nonce`, marks vault entries `erased`, records `erased_at`, and transitions the session to `erased`.

## Safe API Endpoints Added
- `POST /v1/sessions/{session_id}/tokenize` (`sessions:write`) — Detects PII via Phase 2 `DetectionEngine`, registers/reuses session tokens, replaces spans right-to-left preserving exact offsets, and returns `sanitized_text` + non-sensitive token summaries (`entity_type`, `token`, `reused`).
- `GET /v1/sessions/{session_id}/entities` (`sessions:read`) — Returns pseudonymous metadata only (`token`, `entity_type`, `confidence`, `occurrence_count`, timestamps). Never returns plaintext, fingerprints, ciphertexts, or keys.
- **No public detokenization endpoint exists.**
