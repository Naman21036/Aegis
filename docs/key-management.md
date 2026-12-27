# DPDP Shield — Key Management (Self-Hosted)

**Status:** Phase 3 Implemented & Verified
**Module:** `backend/app/vault/key_manager.py`

## Key Inventory (All External to PostgreSQL)
| Variable | Purpose | Format / Requirement |
| :--- | :--- | :--- |
| `VAULT_ENCRYPTION_KEY` | Active `AES-256-GCM` key | Base64-encoded **exact 32 bytes** |
| `VAULT_ENCRYPTION_KEY_VERSION` | Version tag written to `token_vault` | e.g. `v1`, `v2` |
| `VAULT_PREVIOUS_KEYS_JSON` | Optional JSON map of prior AES keys for decryption during rotation | `{"v1": "<base64-32-bytes>"}` |
| `HMAC_SECRET_KEY` | Active `HMAC-SHA-256` fingerprinting key | >=16 bytes, separate from DB & AES key |
| `HMAC_KEY_VERSION` | Version tag written to `session_entities` | e.g. `v1`, `v2` |
| `HMAC_PREVIOUS_KEYS_JSON` | Optional JSON map of prior HMAC keys | `{"v1": "<secret>"}` |

## Generation Commands
```bash
# AES-256 vault encryption key
python -c "import os,base64; print(base64.b64encode(os.urandom(32)).decode())"

# HMAC secret key
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

## Rotation Procedure
1. Generate a new key for version `v2`.
2. Move the previous `v1` key into `VAULT_PREVIOUS_KEYS_JSON='{"v1": "<old_key>"}'`.
3. Set `VAULT_ENCRYPTION_KEY=<new_key>` and `VAULT_ENCRYPTION_KEY_VERSION=v2`.
4. New vault writes use `v2`; active `v1` entries continue decrypting seamlessly via `KeyManager.get_encryption_key("v1")`.
5. Retire `v1` once all `v1` sessions have expired, been re-encrypted, or been erased.

## Production Self-Hosted Practices
- Never commit `.env` or reuse dev keys in production.
- Mount secret files with strict host permissions (`0400`/`0600`).
- Back up PostgreSQL dumps and key material **separately** in encrypted storage; test restore procedures regularly.
- No AWS KMS or cloud key service is required.
