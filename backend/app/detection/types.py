"""Normalized schemas and enums for Indian PII detection."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class EntityType(StrEnum):
    AADHAAR = "AADHAAR"
    PAN = "PAN"
    PHONE = "PHONE"
    EMAIL = "EMAIL"
    UPI = "UPI"
    IFSC = "IFSC"
    BANK_ACCOUNT = "BANK_ACCOUNT"
    PASSPORT = "PASSPORT"
    VOTER_ID = "VOTER_ID"
    PIN_CODE = "PIN_CODE"
    PERSON = "PERSON"
    LOCATION = "LOCATION"
    ADDRESS = "ADDRESS"
    DOB = "DOB"


class DetectionCategory(StrEnum):
    STRUCTURED_IDENTIFIER = "STRUCTURED_IDENTIFIER"
    CONTEXTUAL_ENTITY = "CONTEXTUAL_ENTITY"
    AMBIGUOUS_CANDIDATE = "AMBIGUOUS_CANDIDATE"


class ValidationStatus(StrEnum):
    FORMAT_VALID = "FORMAT_VALID"
    CHECKSUM_VALID = "CHECKSUM_VALID"
    CHECKSUM_INVALID = "CHECKSUM_INVALID"
    FORMAT_CANDIDATE = "FORMAT_CANDIDATE"
    CONTEXT_VALIDATED = "CONTEXT_VALIDATED"
    UNVALIDATED = "UNVALIDATED"


@dataclass(frozen=True, slots=True)
class DetectionSpan:
    """Internal detection span referencing offsets in the original input string."""

    entity_type: EntityType
    start: int
    end: int
    confidence: float
    recognizer: str
    category: DetectionCategory
    validation_status: ValidationStatus
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "entity_type": self.entity_type.value,
            "start": self.start,
            "end": self.end,
            "confidence": round(max(0.0, min(1.0, self.confidence)), 4),
            "recognizer": self.recognizer,
            "category": self.category.value,
            "validation_status": self.validation_status.value,
            "metadata": self.metadata,
        }
