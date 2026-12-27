"""Session request and response schemas (Phases 1 & 3)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SessionCreateRequest(BaseModel):
    """Request payload for creating a bounded tenant-scoped session."""

    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(..., min_length=1, max_length=255)
    external_session_ref: str | None = Field(default=None, min_length=1, max_length=255)
    ttl_seconds: int | None = Field(default=None, ge=60)


class SessionResponse(BaseModel):
    """Safe session metadata response (no internal/vault data)."""

    session_id: uuid.UUID
    user_id: str
    external_session_ref: str | None = None
    status: str
    expires_at: datetime
    closed_at: datetime | None = None
    created_at: datetime


class SessionCloseResponse(BaseModel):
    """Response returned when closing a session."""

    session_id: uuid.UUID
    status: str
    closed_at: datetime | None = None


class SessionEntityResponse(BaseModel):
    """Safe pseudonymous entity metadata (never includes plaintext or fingerprint)."""

    token: str
    entity_type: str
    confidence: float
    occurrence_count: int
    first_seen_at: datetime
    last_seen_at: datetime


class SessionTokenizeRequest(BaseModel):
    """Request payload to tokenize detected entities inside an owned session."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(..., min_length=0)
    user_id: str = Field(..., min_length=1, max_length=255)
    language: Literal["en", "hi", "hinglish", "auto"] = "auto"


class TokenReplacementSummary(BaseModel):
    entity_type: str
    token: str
    reused: bool


class SessionTokenizeResponse(BaseModel):
    """Sanitized text and token summary (no vault keys, fingerprints, or raw values)."""

    session_id: uuid.UUID
    sanitized_text: str
    replacements: list[TokenReplacementSummary]
    degraded: bool
