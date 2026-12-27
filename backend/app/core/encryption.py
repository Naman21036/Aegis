"""Cryptographic primitives for SessionVault: AES-256-GCM and HMAC-SHA-256.

Uses Python's `cryptography` library exclusively — no custom algorithms.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

AES_256_KEY_BYTES = 32
GCM_NONCE_BYTES = 12  # 96-bit unique nonce per encryption operation
FINGERPRINT_DOMAIN = "dpdp-fp:v1"
AAD_DOMAIN = "dpdp-vault:v1"


def decode_aes_key(b64_key: str) -> bytes:
    """Decode and strictly validate a base64-encoded 32-byte AES-256 key."""
    try:
        raw = base64.b64decode(b64_key.encode("utf-8"), validate=True)
    except Exception as exc:
        raise ValueError("VAULT_ENCRYPTION_KEY must be valid base64.") from exc
    if len(raw) != AES_256_KEY_BYTES:
        raise ValueError(
            f"VAULT_ENCRYPTION_KEY must decode to exactly {AES_256_KEY_BYTES} bytes."
        )
    return raw


def generate_aes_256_key_b64() -> str:
    """Generate a CSPRNG base64-encoded 32-byte AES-256 key (for dev/test/provisioning)."""
    return base64.b64encode(os.urandom(AES_256_KEY_BYTES)).decode("ascii")


def normalize_entity_value(entity_type: str, value: str) -> str:
    """Normalize an entity value conservatively for session-scoped matching."""
    stripped = re.sub(r"\s+", " ", value.strip())
    etype = entity_type.upper()

    if etype in ("AADHAAR", "BANK_ACCOUNT", "PIN_CODE"):
        return re.sub(r"\D", "", stripped)
    if etype == "PHONE":
        digits = re.sub(r"\D", "", stripped)
        if digits.startswith("91") and len(digits) == 12:
            digits = digits[2:]
        elif digits.startswith("0") and len(digits) == 11:
            digits = digits[1:]
        return digits
    if etype in ("PAN", "IFSC", "PASSPORT", "VOTER_ID"):
        return stripped.upper()
    if etype in ("EMAIL", "UPI"):
        return stripped.lower()
    if etype == "DOB":
        return stripped.replace(".", "/").replace("-", "/")
    # Contextual entities (PERSON, LOCATION, ADDRESS): conservative whitespace + casefold
    return stripped.casefold()


def build_fingerprint_scope_bytes(
    *,
    tenant_id: str,
    session_id: str,
    entity_type: str,
    normalized_value: str,
) -> bytes:
    """Build domain-separated canonical input for HMAC-SHA-256 fingerprinting."""
    canonical = (
        f"{FINGERPRINT_DOMAIN}|{tenant_id}|{session_id}|{entity_type.upper()}|{normalized_value}"
    )
    return canonical.encode("utf-8")


def compute_entity_fingerprint(
    *,
    hmac_key: bytes,
    tenant_id: str,
    session_id: str,
    entity_type: str,
    value: str,
) -> bytes:
    """Compute keyed HMAC-SHA-256 fingerprint scoped to tenant, session, and entity type."""
    normalized = normalize_entity_value(entity_type, value)
    message = build_fingerprint_scope_bytes(
        tenant_id=tenant_id,
        session_id=session_id,
        entity_type=entity_type,
        normalized_value=normalized,
    )
    return hmac.new(hmac_key, message, hashlib.sha256).digest()


def build_vault_aad(
    *,
    tenant_id: str,
    session_id: str,
    entity_type: str,
    token: str,
    key_version: str,
) -> bytes:
    """Build Additional Authenticated Data binding ciphertext to its exact ownership scope."""
    canonical = (
        f"{AAD_DOMAIN}|{tenant_id}|{session_id}|{entity_type.upper()}|{token}|{key_version}"
    )
    return canonical.encode("utf-8")


@dataclass(frozen=True, slots=True)
class EncryptedPayload:
    ciphertext: bytes
    nonce: bytes


def encrypt_vault_value(
    *,
    aes_key: bytes,
    plaintext: str,
    aad: bytes,
) -> EncryptedPayload:
    """Encrypt a plaintext string with AES-256-GCM using a unique CSPRNG 96-bit nonce."""
    if len(aes_key) != AES_256_KEY_BYTES:
        raise ValueError(f"AES key must be exactly {AES_256_KEY_BYTES} bytes.")
    nonce = os.urandom(GCM_NONCE_BYTES)
    aesgcm = AESGCM(aes_key)
    ciphertext = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), aad)
    return EncryptedPayload(ciphertext=ciphertext, nonce=nonce)


def decrypt_vault_value(
    *,
    aes_key: bytes,
    ciphertext: bytes,
    nonce: bytes,
    aad: bytes,
) -> str:
    """Decrypt and authenticate an AES-256-GCM vault entry."""
    if len(aes_key) != AES_256_KEY_BYTES:
        raise ValueError(f"AES key must be exactly {AES_256_KEY_BYTES} bytes.")
    if len(nonce) != GCM_NONCE_BYTES:
        raise ValueError(f"GCM nonce must be exactly {GCM_NONCE_BYTES} bytes.")
    aesgcm = AESGCM(aes_key)
    try:
        plaintext_bytes = aesgcm.decrypt(nonce, ciphertext, aad)
    except InvalidTag as exc:
        raise ValueError("Vault ciphertext authentication failed.") from exc
    return plaintext_bytes.decode("utf-8")
