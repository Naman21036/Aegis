# DPDP Shield — Token Vault Security

**Status:** Phase 3 Implemented & Verified
**Modules:** `backend/app/core/encryption.py`, `backend/app/vault/repository.py`, `backend/app/models/token_vault.py`

## Cryptographic Controls
- **Encryption at rest:** `AES-256-GCM` via Python `cryptography` (`AESGCM`), strictly requiring a 32-byte (256-bit) key.
- **Unique nonces:** Fresh CSPRNG 96-bit (`12`-byte) nonce generated via `os.urandom(12)` for every encryption operation.
- **Additional Authenticated Data (AAD):** Every ciphertext is cryptographically bound to:
  `dpdp-vault:v1|<tenant_id>|<session_id>|<entity_type>|<token>|<encryption_key_version>`
  Any attempt to relocate ciphertext across tenants, sessions, entity types, tokens, or key versions fails tag verification (`InvalidTag`).
- **Scoped Fingerprinting:** Keyed `HMAC-SHA-256` with domain separation:
  `dpdp-fp:v1|<tenant_id>|<session_id>|<entity_type>|<normalized_value>`
  Plain SHA hashes are never used. Fingerprints are never returned by public APIs.

## Controlled Detokenization
`SessionPrivacyManager.detokenize_value()` is an internal-only backend method (no public HTTP route). It:
1. Verifies tenant, user, session ownership, active status, and non-expiry.
2. Verifies the token belongs to the exact `(tenant_id, session_id)`.
3. Rejects `expired` or `erased` vault entries.
4. Decrypts only the single requested value with AAD verification.
5. Emits a privacy-safe audit log (`event=privileged_vault_detokenize`, `tenant_id`, `session_id`, `entity_type`, `token`, `encryption_key_version`, `actor`) — **never** the decrypted plaintext.

## Limitations & Assumptions
- Pseudonymization is reversible inside an authorized backend scope; it is **not** irreversible anonymization.
- Physical erasure from offline PostgreSQL backups or disk media is not guaranteed by row deletion/nulling alone; backups must expire or their keys must be retired.
