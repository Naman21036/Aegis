"""Base protocol for independently testable PII recognizers."""

from __future__ import annotations

from typing import Protocol

from app.detection.types import DetectionSpan


class BaseRecognizer(Protocol):
    """All recognizers return DetectionSpan offsets into the original text."""

    name: str

    def detect(self, text: str, *, language: str = "auto") -> list[DetectionSpan]:
        """Inspect text and return raw candidate spans."""
        ...
