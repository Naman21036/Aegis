# ADR 0005: AES-256-GCM and HMAC-SHA-256 for Vault Protection

- **Status:** Accepted (Phase 0)

## Context
The `token_vault` stores reversible mappings of original personal identifiers at rest, while `session_entities` must deterministically match repeated occurrences of an entity within a session without storing plaintext PII or using weak plain hashes that are trivially brute-forced (e.g., 10-digit Indian phone numbers or 12-digit Aadhaar numbers).

## Decision
- Encrypt original values in `token_vault` using **AES-256-GCM** with a unique 96-bit nonce per encryption, key version metadata (`encryption_key_version`), and Additional Authenticated Data (AAD) binding the ciphertext to `(tenant_id, session_id, entity_type, token, encryption_key_version)`.
- Compute duplicate-detection fingerprints using **HMAC-SHA-256** with a dedicated secret key (`HMAC_SECRET_KEY`) kept separate from both the database and `VAULT_ENCRYPTION_KEY`.
- Validate key length and presence at application startup; never store keys in the database or source control.

## Rationale
- AES-256-GCM provides both confidentiality and integrity/tamper detection via Python's `cryptography` library.
- AAD prevents ciphertext transplantation across sessions or tenants.
- Keyed HMAC-SHA-256 prevents offline rainbow-table/brute-force reversal of low-entropy PII if the database is leaked.

## Alternatives Considered
- **Plain SHA-256 hashes for deduplication:** Rejected due to trivial brute-force recovery of low-entropy identifiers.
- **AES-CBC without MAC / unauthenticated encryption:** Rejected because it lacks built-in integrity protection and is vulnerable to padding/tampering attacks.
- **Storing plaintext mappings in PostgreSQL:** Rejected as unacceptable risk for a privacy gateway.

## Consequences
- **Positive:** Strong cryptographic protection at rest, tamper detection, safe concurrent deduplication.
- **Negative:** Requires disciplined external key storage, key versioning, rotation procedures, and separate encrypted backups.
