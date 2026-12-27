# DPDP Shield — Backend Erasure Adapters & Verification (Phase 6)

| Adapter | Status | Deletion Strategy | Verification Strategy |
| :--- | :--- | :--- | :--- |
| `TokenVaultErasureAdapter` | **IMPLEMENTED** | Hard delete `token_vault` & `session_entities` rows | `sql_count_zero` |
| `RedisErasureAdapter` | **IMPLEMENTED** | Exact namespaced `DEL` (no broad wildcards) | `redis_exists_zero` |
| `PostgresErasureAdapter` | **IMPLEMENTED** | Mark `privacy_sessions` `erased` & clear `external_session_ref` (preserve `audit_events`) | `sql_status_erased_check` |
| `QdrantErasureAdapter` | Planned (Phase 7) | Not yet integrated | N/A |
| `LocalObjectStorageAdapter` | Planned | Not yet integrated | N/A |

Verification statuses: `DELETED_AND_VERIFIED`, `NOT_FOUND`, `DELETION_FAILED`, `VERIFICATION_FAILED`, `PENDING_VERIFICATION`, `BLOCKED_BY_RETENTION`.

Note on cryptographic erasure: deleting a `token_vault` row removes live ciphertext, nonces, and fingerprints, but does **not** cryptographically erase historical offline backups while the shared encryption key remains active.
