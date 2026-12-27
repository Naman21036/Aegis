"""Internal normalized types for AI Privacy Gateway (Phase 4)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

MessageRole = Literal["system", "user", "assistant", "tool"]


@dataclass(slots=True)
class NormalizedToolFunction:
    name: str
    arguments: str


@dataclass(slots=True)
class NormalizedToolCall:
    id: str
    type: str
    function: NormalizedToolFunction


@dataclass(slots=True)
class NormalizedMessage:
    role: MessageRole
    content: str
    name: str | None = None
    tool_call_id: str | None = None
    tool_calls: list[NormalizedToolCall] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ProviderRequest:
    provider: str
    model: str
    messages: list[NormalizedMessage]
    temperature: float | None = None
    max_tokens: int | None = None


@dataclass(frozen=True, slots=True)
class ProviderResponse:
    provider: str
    model: str
    message: NormalizedMessage
    finish_reason: str | None = None
    usage: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class OutboundInspectionResult:
    safe: bool
    reason_code: str | None = None
    leaked_entity_types: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ResponseScanResult:
    message: NormalizedMessage
    outcome: Literal["clean", "redacted", "blocked"]
    detected_types: list[str] = field(default_factory=list)
    redaction_count: int = 0


@dataclass(frozen=True, slots=True)
class GatewayResult:
    request_id: str | None
    session_id: str
    provider: str
    model: str
    message: NormalizedMessage
    finish_reason: str | None
    outcome: str
    entities_detected: int
    entity_types: list[str]
    actions_summary: dict[str, int]
    response_scan_outcome: str
    degraded: bool
    latency_ms: float
    usage: dict[str, int] = field(default_factory=dict)
    policy_id: str | None = None
    policy_version: int | None = None
    provider_config_version: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)
