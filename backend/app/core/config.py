"""Centralized application configuration using Pydantic Settings."""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Validated runtime settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "dpdp-shield"
    app_env: Literal["development", "production", "test"] = "development"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # Security
    secret_key: str = Field(..., min_length=32)

    # PostgreSQL (asyncpg)
    database_url: str = Field(..., min_length=1)

    # Redis
    redis_url: str = Field(default="redis://localhost:6379/0", min_length=1)
    redis_namespace: str = Field(default="dpdp_shield", min_length=1)

    # HTTP / API hardening
    cors_allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:3000"]
    )
    max_request_body_bytes: int = Field(default=1_048_576, ge=1024, le=50_000_000)

    # Session lifecycle bounds
    default_session_ttl_seconds: int = Field(default=3600, ge=60, le=604_800)
    max_session_ttl_seconds: int = Field(default=86_400, ge=60, le=2_592_000)

    # PII Detection (Phase 2)
    enable_nlp_detection: bool = True
    spacy_model_name: str = Field(default="en_core_web_sm", min_length=1)
    max_detect_text_chars: int = Field(default=50_000, ge=100, le=500_000)

    # SessionVault & Key Management (Phase 3)
    vault_encryption_key: str | None = None
    vault_encryption_key_version: str = Field(default="v1", min_length=1, max_length=64)
    vault_previous_keys_json: str | None = None
    hmac_secret_key: str | None = None
    hmac_key_version: str = Field(default="v1", min_length=1, max_length=64)
    hmac_previous_keys_json: str | None = None

    # AI Privacy Gateway & Mistral (Phase 4)
    mistral_api_key: str | None = None
    mistral_base_url: str = Field(default="https://api.mistral.ai", min_length=1)
    default_llm_provider: str = Field(default="mistral", min_length=1)
    default_llm_model: str = Field(default="mistral-small-latest", min_length=1)
    llm_timeout_seconds: float = Field(default=30.0, ge=1.0, le=120.0)
    llm_max_retries: int = Field(default=2, ge=0, le=5)
    max_chat_messages: int = Field(default=50, ge=1, le=200)
    response_pii_action: Literal["redact", "block"] = "redact"

    # Privacy-aware RAG (Phase 7)
    qdrant_url: str | None = None
    qdrant_api_key: str | None = None
    embedding_dimension: int = Field(default=384, ge=32, le=4096)

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def validate_environment_rules(self) -> Settings:
        if self.default_session_ttl_seconds > self.max_session_ttl_seconds:
            raise ValueError("DEFAULT_SESSION_TTL_SECONDS cannot exceed MAX_SESSION_TTL_SECONDS")

        if self.app_env == "production":
            if self.debug:
                raise ValueError("DEBUG must be false in production")
            if any(origin == "*" for origin in self.cors_allowed_origins):
                raise ValueError("Wildcard CORS origins are forbidden in production")
            lowered = self.secret_key.lower()
            if "replace_with" in lowered or "changeme" in lowered:
                raise ValueError("SECRET_KEY must be replaced with a real random secret")

        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance validated from the environment."""
    return Settings()
