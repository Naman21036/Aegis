"""Confidence normalization, deduplication, and deterministic overlap resolution."""

from __future__ import annotations

from app.detection.types import DetectionCategory, DetectionSpan, EntityType, ValidationStatus

# Higher number = higher resolution priority on overlapping spans
_ENTITY_PRIORITY: dict[EntityType, int] = {
    EntityType.EMAIL: 100,
    EntityType.UPI: 98,
    EntityType.PAN: 96,
    EntityType.IFSC: 95,
    EntityType.AADHAAR: 94,
    EntityType.VOTER_ID: 92,
    EntityType.PASSPORT: 90,
    EntityType.PHONE: 88,
    EntityType.BANK_ACCOUNT: 85,
    EntityType.PIN_CODE: 80,
    EntityType.DOB: 78,
    EntityType.ADDRESS: 70,
    EntityType.PERSON: 60,
    EntityType.LOCATION: 55,
}

_VALIDATION_PRIORITY: dict[ValidationStatus, int] = {
    ValidationStatus.CHECKSUM_VALID: 5,
    ValidationStatus.FORMAT_VALID: 4,
    ValidationStatus.CONTEXT_VALIDATED: 3,
    ValidationStatus.FORMAT_CANDIDATE: 2,
    ValidationStatus.CHECKSUM_INVALID: 1,
    ValidationStatus.UNVALIDATED: 0,
}


def _normalize_confidence(span: DetectionSpan) -> DetectionSpan:
    clamped = round(max(0.0, min(1.0, span.confidence)), 4)
    if clamped == span.confidence:
        return span
    return DetectionSpan(
        entity_type=span.entity_type,
        start=span.start,
        end=span.end,
        confidence=clamped,
        recognizer=span.recognizer,
        category=span.category,
        validation_status=span.validation_status,
        metadata=dict(span.metadata),
    )


def _rank_key(span: DetectionSpan) -> tuple[int, int, int, float, int, str]:
    has_context = 1 if span.metadata.get("has_context") else 0
    return (
        has_context if span.entity_type in (EntityType.AADHAAR, EntityType.BANK_ACCOUNT) else 0,
        _ENTITY_PRIORITY.get(span.entity_type, 0),
        _VALIDATION_PRIORITY.get(span.validation_status, 0),
        span.confidence,
        span.end - span.start,
        span.recognizer,
    )


def _overlaps(a: DetectionSpan, b: DetectionSpan) -> bool:
    return a.start < b.end and b.start < a.end


def resolve_detections(
    spans: list[DetectionSpan],
    *,
    text_length: int,
    min_confidence: float = 0.0,
) -> list[DetectionSpan]:
    """Deduplicate, resolve overlaps deterministically, and preserve ambiguity notes."""
    valid: list[DetectionSpan] = []
    for raw in spans:
        if raw.start < 0 or raw.end <= raw.start or raw.end > text_length:
            continue
        norm = _normalize_confidence(raw)
        if norm.confidence < min_confidence:
            continue
        valid.append(norm)

    # Deduplicate identical (entity_type, start, end) keeping highest-ranked recognizer
    by_exact: dict[tuple[EntityType, int, int], DetectionSpan] = {}
    for span in valid:
        key = (span.entity_type, span.start, span.end)
        prev = by_exact.get(key)
        if prev is None or _rank_key(span) > _rank_key(prev):
            by_exact[key] = span

    # Rank candidates for overlap resolution
    ranked = sorted(by_exact.values(), key=_rank_key, reverse=True)
    accepted: list[DetectionSpan] = []

    for candidate in ranked:
        conflicts = [idx for idx, existing in enumerate(accepted) if _overlaps(candidate, existing)]
        if not conflicts:
            accepted.append(candidate)
            continue

        # Preserve safe metadata about suppressed overlapping candidate types
        for idx in conflicts:
            winner = accepted[idx]
            meta = dict(winner.metadata)
            overlaps = list(meta.get("overlapping_types", []))
            if candidate.entity_type.value not in overlaps:
                overlaps.append(candidate.entity_type.value)
            meta["overlapping_types"] = sorted(overlaps)
            if (
                candidate.confidence >= winner.confidence - 0.1
                and candidate.category != DetectionCategory.CONTEXTUAL_ENTITY
            ):
                meta["ambiguous"] = True
            accepted[idx] = DetectionSpan(
                entity_type=winner.entity_type,
                start=winner.start,
                end=winner.end,
                confidence=winner.confidence,
                recognizer=winner.recognizer,
                category=winner.category,
                validation_status=winner.validation_status,
                metadata=meta,
            )

    # Deterministic output ordering: start offset, end offset, entity type
    accepted.sort(key=lambda s: (s.start, s.end, s.entity_type.value))
    return accepted
