"""Final fail-closed outbound payload inspector run immediately before provider egress."""

from __future__ import annotations

from app.detection.engine import DetectionEngine
from app.detection.types import EntityType
from app.gateway.types import NormalizedMessage, OutboundInspectionResult

# High-confidence structured identifiers that must NEVER remain raw in outbound payloads
_BLOCKED_OUTBOUND_TYPES: frozenset[EntityType] = frozenset(
    {
        EntityType.AADHAAR,
        EntityType.PAN,
        EntityType.PHONE,
        EntityType.EMAIL,
        EntityType.UPI,
        EntityType.IFSC,
        EntityType.BANK_ACCOUNT,
        EntityType.PASSPORT,
        EntityType.VOTER_ID,
        EntityType.PIN_CODE,
    }
)


def _iter_message_texts(messages: list[NormalizedMessage]) -> list[str]:
    texts: list[str] = []
    for msg in messages:
        if msg.content:
            texts.append(msg.content)
        for tc in msg.tool_calls:
            if tc.function.arguments:
                texts.append(tc.function.arguments)
    return texts


def inspect_outbound_payload(
    messages: list[NormalizedMessage],
    *,
    known_originals: set[str],
    detection_engine: DetectionEngine,
) -> OutboundInspectionResult:
    """Verify no known original values or raw structured IDs remain in outbound text."""
    texts = _iter_message_texts(messages)
    combined = "\n".join(texts)

    # 1. Exact check for any original sensitive value captured during this request
    for orig in known_originals:
        candidate = orig.strip()
        if len(candidate) >= 4 and candidate in combined:
            return OutboundInspectionResult(
                safe=False,
                reason_code="known_original_present",
                leaked_entity_types=["KNOWN_ORIGINAL"],
            )

    # 2. Independent detection re-check for structured identifiers
    leaked_types: set[str] = set()
    for text in texts:
        res = detection_engine.detect(text, language="auto")
        for span in res.entities:
            if span.entity_type in _BLOCKED_OUTBOUND_TYPES:
                leaked_types.add(span.entity_type.value)

    if leaked_types:
        return OutboundInspectionResult(
            safe=False,
            reason_code="residual_identifier_detected",
            leaked_entity_types=sorted(leaked_types),
        )

    return OutboundInspectionResult(safe=True)
