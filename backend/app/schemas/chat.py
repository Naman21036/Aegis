"""Request and response schemas for POST /v1/chat/completions (Phase 4)."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ChatToolFunction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., min_length=1, max_length=128)
    arguments: str | dict[str, Any] = ""


class ChatToolCall(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(default="", max_length=128)
    type: str = Field(default="function", max_length=32)
    function: ChatToolFunction


class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["system", "user", "assistant", "tool"]
    content: str | list[dict[str, Any]] | dict[str, Any] | None = ""
    name: str | None = Field(default=None, max_length=128)
    tool_call_id: str | None = Field(default=None, max_length=128)
    tool_calls: list[ChatToolCall] | None = None


class ChatCompletionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: uuid.UUID
    user_id: str = Field(..., min_length=1, max_length=255)
    messages: list[ChatMessage] = Field(..., min_length=1)
    provider: str | None = Field(default=None, min_length=1, max_length=64)
    model: str | None = Field(default=None, min_length=1, max_length=128)
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1, le=32_768)
    language: Literal["en", "hi", "hinglish", "auto"] = "auto"
    policy_id: uuid.UUID | None = None
    data_classification: Literal["public", "internal", "confidential", "restricted"] = "internal"
    operation: str = Field(default="chat_completion", min_length=1, max_length=64)


class ChatMessageResponse(BaseModel):
    role: str
    content: str
    tool_calls: list[ChatToolCall] = Field(default_factory=list)


class PrivacyMetadata(BaseModel):
    outcome: str
    policy_id: uuid.UUID | None = None
    policy_version: int | None = None
    provider_config_version: int | None = None
    entities_detected: int
    entity_types: list[str]
    actions_summary: dict[str, int]
    response_scan_outcome: str
    degraded: bool
    latency_ms: float


class ChatCompletionResponse(BaseModel):
    request_id: str | None = None
    session_id: uuid.UUID
    provider: str
    model: str
    message: ChatMessageResponse
    finish_reason: str | None = None
    usage: dict[str, int] = Field(default_factory=dict)
    privacy_metadata: PrivacyMetadata
