"""Untrusted provider response scanner (text + supported tool arguments)."""

from __future__ import annotations

from typing import Literal

from app.detection.engine import DetectionEngine
from app.gateway.types import (
    NormalizedMessage,
    NormalizedToolCall,
    NormalizedToolFunction,
    ResponseScanResult,
)


def _scan_and_redact_text(
    text: str,
    *,
    detection_engine: DetectionEngine,
    known_originals: set[str],
) -> tuple[str, list[str], int]:
    """Detect structured/contextual PII and echoed originals inside untrusted text."""
    if not text:
        return text, [], 0

    detected_types: set[str] = set()
    redaction_count = 0
    sanitized = text

    # 1. Detect newly generated PII via Phase 2 engine
    detection = detection_engine.detect(sanitized, language="auto")
    if detection.entities:
        for span in sorted(detection.entities, key=lambda s: s.start, reverse=True):
            marker = f"[REDACTED_{span.entity_type.value}]"
            sanitized = sanitized[: span.start] + marker + sanitized[span.end :]
            detected_types.add(span.entity_type.value)
            redaction_count += 1

    # 2. Catch any echoed original value from the current request
    for orig in sorted(known_originals, key=len, reverse=True):
        candidate = orig.strip()
        if len(candidate) >= 4 and candidate in sanitized:
            sanitized = sanitized.replace(candidate, "[REDACTED_ORIGINAL]")
            detected_types.add("ECHOED_ORIGINAL")
            redaction_count += 1

    return sanitized, sorted(detected_types), redaction_count


def scan_provider_response(
    message: NormalizedMessage,
    *,
    detection_engine: DetectionEngine,
    known_originals: set[str],
    action: Literal["redact", "block"] = "redact",
) -> ResponseScanResult:
    """Scan model text and supported tool call arguments before returning to the client."""
    all_types: set[str] = set()
    total_redactions = 0

    cleaned_content, content_types, content_count = _scan_and_redact_text(
        message.content,
        detection_engine=detection_engine,
        known_originals=known_originals,
    )
    all_types.update(content_types)
    total_redactions += content_count

    cleaned_tool_calls: list[NormalizedToolCall] = []
    for tc in message.tool_calls:
        cleaned_args, arg_types, arg_count = _scan_and_redact_text(
            tc.function.arguments,
            detection_engine=detection_engine,
            known_originals=known_originals,
        )
        all_types.update(arg_types)
        total_redactions += arg_count
        cleaned_tool_calls.append(
            NormalizedToolCall(
                id=tc.id,
                type=tc.type,
                function=NormalizedToolFunction(name=tc.function.name, arguments=cleaned_args),
            )
        )

    if total_redactions == 0:
        return ResponseScanResult(
            message=message,
            outcome="clean",
            detected_types=[],
            redaction_count=0,
        )

    if action == "block":
        return ResponseScanResult(
            message=NormalizedMessage(role=message.role, content=""),
            outcome="blocked",
            detected_types=sorted(all_types),
            redaction_count=total_redactions,
        )

    return ResponseScanResult(
        message=NormalizedMessage(
            role=message.role,
            content=cleaned_content,
            name=message.name,
            tool_call_id=message.tool_call_id,
            tool_calls=cleaned_tool_calls,
        ),
        outcome="redacted",
        detected_types=sorted(all_types),
        redaction_count=total_redactions,
    )
