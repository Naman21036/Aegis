"""Cryptographic helpers for API credential generation and verification."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

API_KEY_PREFIX_TAG = "dpdp_"
API_KEY_LOOKUP_PREFIX_LEN = 12  # e.g. "dpdp_abcdef1"

_password_hasher = PasswordHasher()


@dataclass(frozen=True, slots=True)
class GeneratedApiKey:
    """Container returned once at API key creation time."""

    raw_key: str
    key_prefix: str
    key_hash: str


def generate_api_key(secret_key: str) -> GeneratedApiKey:
    """Generate a cryptographically secure API key and its keyed HMAC digest.

    We use HMAC-SHA-256 keyed with SECRET_KEY for high-entropy API keys so lookup
    by indexed digest is constant-time and resistant to offline database leaks.
    """
    token = secrets.token_urlsafe(32)
    raw_key = f"{API_KEY_PREFIX_TAG}{token}"
    key_prefix = raw_key[:API_KEY_LOOKUP_PREFIX_LEN]
    key_hash = compute_api_key_digest(raw_key, secret_key)
    return GeneratedApiKey(raw_key=raw_key, key_prefix=key_prefix, key_hash=key_hash)


def compute_api_key_digest(raw_key: str, secret_key: str) -> str:
    """Compute a keyed HMAC-SHA-256 hex digest for an API credential."""
    return hmac.new(
        secret_key.encode("utf-8"),
        raw_key.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_api_key_digest(raw_key: str, expected_digest: str, secret_key: str) -> bool:
    """Verify an API key digest in constant time."""
    actual = compute_api_key_digest(raw_key, secret_key)
    return hmac.compare_digest(actual, expected_digest)


def extract_api_key_prefix(raw_key: str) -> str:
    """Extract the non-secret identifying prefix from an API key."""
    return raw_key[:API_KEY_LOOKUP_PREFIX_LEN]


def is_valid_api_key_format(raw_key: str) -> bool:
    """Basic format check before hitting the database."""
    return (
        isinstance(raw_key, str)
        and raw_key.startswith(API_KEY_PREFIX_TAG)
        and len(raw_key) >= 24
        and len(raw_key) <= 256
    )


def hash_password(password: str) -> str:
    """Hash a password with Argon2id (available for future operator auth)."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a password against an Argon2id hash."""
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False
