"""Reusable interfaces for modality-specific media inspection (images, audio, docs)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


class OcrEngine(Protocol):
    """Pluggable OCR extractor returning plain text from verified image bytes."""

    name: str

    def extract_text(self, image_bytes: bytes) -> str:
        """Extract text from validated image bytes."""
        ...


@dataclass(frozen=True, slots=True)
class MediaInspectionResult:
    safe: bool
    modality: str
    mime_type: str | None = None
    width: int | None = None
    height: int | None = None
    has_metadata: bool = False
    ocr_status: str = "unavailable"
    extracted_entity_types: list[str] = field(default_factory=list)
    decision: str = "reject"
    reason: str | None = None
