"""External-to-DB key management supporting versioned AES-256 and HMAC keys."""

from __future__ import annotations

import json

from app.core.encryption import decode_aes_key


class KeyConfigurationError(RuntimeError):
    """Raised when required encryption or HMAC keys are missing or invalid."""


class KeyManager:
    """Manages active and previous versioned cryptographic keys outside PostgreSQL."""

    def __init__(
        self,
        *,
        active_encryption_version: str = "v1",
        active_encryption_key_b64: str | None = None,
        previous_encryption_keys_json: str | None = None,
        active_hmac_version: str = "v1",
        active_hmac_key: str | None = None,
        previous_hmac_keys_json: str | None = None,
    ) -> None:
        self.active_encryption_version = active_encryption_version
        self.active_hmac_version = active_hmac_version

        self._encryption_keys: dict[str, bytes] = {}
        self._hmac_keys: dict[str, bytes] = {}

        if active_encryption_key_b64:
            self._encryption_keys[active_encryption_version] = decode_aes_key(
                active_encryption_key_b64
            )
        if previous_encryption_keys_json:
            parsed = json.loads(previous_encryption_keys_json)
            if not isinstance(parsed, dict):
                raise KeyConfigurationError("VAULT_PREVIOUS_KEYS_JSON must be a JSON object.")
            for ver, b64_key in parsed.items():
                self._encryption_keys[str(ver)] = decode_aes_key(str(b64_key))

        if active_hmac_key:
            key_bytes = active_hmac_key.encode("utf-8")
            if len(key_bytes) < 16:
                raise KeyConfigurationError("HMAC_SECRET_KEY must be at least 16 bytes.")
            self._hmac_keys[active_hmac_version] = key_bytes
        if previous_hmac_keys_json:
            parsed_hmac = json.loads(previous_hmac_keys_json)
            if not isinstance(parsed_hmac, dict):
                raise KeyConfigurationError("HMAC_PREVIOUS_KEYS_JSON must be a JSON object.")
            for ver, raw_key in parsed_hmac.items():
                kb = str(raw_key).encode("utf-8")
                if len(kb) < 16:
                    raise KeyConfigurationError(
                        f"Previous HMAC key for version {ver} must be at least 16 bytes."
                    )
                self._hmac_keys[str(ver)] = kb

    @property
    def is_configured(self) -> bool:
        return (
            self.active_encryption_version in self._encryption_keys
            and self.active_hmac_version in self._hmac_keys
        )

    def get_active_encryption_key(self) -> tuple[str, bytes]:
        key = self._encryption_keys.get(self.active_encryption_version)
        if key is None:
            raise KeyConfigurationError(
                "VAULT_ENCRYPTION_KEY is not configured for the active key version."
            )
        return self.active_encryption_version, key

    def get_encryption_key(self, version: str) -> bytes:
        key = self._encryption_keys.get(version)
        if key is None:
            raise KeyConfigurationError(
                f"Encryption key version '{version}' is not available."
            )
        return key

    def get_active_hmac_key(self) -> tuple[str, bytes]:
        key = self._hmac_keys.get(self.active_hmac_version)
        if key is None:
            raise KeyConfigurationError(
                "HMAC_SECRET_KEY is not configured for the active key version."
            )
        return self.active_hmac_version, key

    def get_hmac_key(self, version: str) -> bytes:
        key = self._hmac_keys.get(version)
        if key is None:
            raise KeyConfigurationError(f"HMAC key version '{version}' is not available.")
        return key
