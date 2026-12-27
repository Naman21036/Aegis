"""Request and response schemas for POST /v1/detect (Phase 2)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.detection.types import EntityType


class DetectRequest(BaseModel):
    """Detection request payload (no raw text is logged or persisted)."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(..., min_length=0)
    language: Literal["en", "hi", "hinglish", "auto"] = "auto"
    entity_types: list[EntityType] | None = None
    min_confidence: float = Field(default=0.0, ge=0.0, le=1.0)


class DetectedEntityResponse(BaseModel):
    """Normalized detection span referencing original input offsets."""

    entity_type: str
    start: int
    end: int
    confidence: float
    recognizer: str
    category: str
    validation_status: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class DetectResponse(BaseModel):
    """Detection API response without echoing raw request text."""

    request_id: str | None = None
    entities: list[DetectedEntityResponse]
    nlp_status: str
    nlp_model: str | None = None
    degraded: bool
    latency_ms: float
