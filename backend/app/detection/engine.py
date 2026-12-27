"""Central Indian PII Detection Engine orchestrating all recognizers."""

from __future__ import annotations

import time
import unicodedata
from dataclasses import dataclass

from app.detection.recognizers.contextual import (
    MultilingualCueRecognizer,
    PresidioSpacyRecognizer,
)
from app.detection.recognizers.structured import build_structured_recognizers
from app.detection.resolver import resolve_detections
from app.detection.types import DetectionSpan, EntityType


@dataclass(frozen=True, slots=True)
class DetectionEngineResult:
    """Structured output from one DetectionEngine.detect() invocation."""

    entities: list[DetectionSpan]
    nlp_status: str
    nlp_model: str | None
    degraded: bool
    latency_ms: float


class DetectionEngine:
    """Orchestrates deterministic recognizers, contextual NER, and overlap resolution.

    Does NOT perform policy enforcement, masking, tokenization, or LLM calls.
    """

    def __init__(
        self,
        *,
        enable_nlp: bool = True,
        spacy_model_name: str = "en_core_web_sm",
    ) -> None:
        self._structured_recognizers = build_structured_recognizers()
        self._cue_recognizer = MultilingualCueRecognizer()
        self._nlp_recognizer = PresidioSpacyRecognizer(
            model_name=spacy_model_name,
            enabled=enable_nlp,
        )

    @property
    def nlp_status(self) -> str:
        return self._nlp_recognizer.status

    @property
    def nlp_model(self) -> str | None:
        return self._nlp_recognizer.model_version

    def load_models(self) -> None:
        """Load optional NLP models once at startup (no auto-downloads)."""
        self._nlp_recognizer.load()

    def _detect_script_hint(self, text: str) -> str:
        has_devanagari = any("\u0900" <= ch <= "\u097f" for ch in text)
        has_latin = any("a" <= ch.lower() <= "z" for ch in text)
        if has_devanagari and has_latin:
            return "mixed"
        if has_devanagari:
            return "devanagari"
        return "latin"

    def detect(
        self,
        text: str,
        *,
        language: str = "auto",
        entity_types: list[EntityType] | None = None,
        min_confidence: float = 0.0,
    ) -> DetectionEngineResult:
        """Detect Indian PII entities while preserving exact original offsets."""
        start_time = time.perf_counter()

        # Normalize NFC only if length is preserved so offsets always index original text
        normalized = unicodedata.normalize("NFC", text)
        working_text = normalized if len(normalized) == len(text) else text
        script_hint = self._detect_script_hint(working_text)

        raw_spans: list[DetectionSpan] = []

        for recognizer in self._structured_recognizers:
            raw_spans.extend(recognizer.detect(working_text, language=language))  # type: ignore[attr-defined]

        raw_spans.extend(self._cue_recognizer.detect(working_text, language=language))
        raw_spans.extend(self._nlp_recognizer.detect(working_text, language=language))

        if entity_types:
            allowed = set(entity_types)
            raw_spans = [s for s in raw_spans if s.entity_type in allowed]

        resolved = resolve_detections(
            raw_spans,
            text_length=len(text),
            min_confidence=min_confidence,
        )

        # Attach safe script metadata without copying raw content
        enriched: list[DetectionSpan] = []
        for span in resolved:
            meta = dict(span.metadata)
            meta.setdefault("script", script_hint)
            enriched.append(
                DetectionSpan(
                    entity_type=span.entity_type,
                    start=span.start,
                    end=span.end,
                    confidence=span.confidence,
                    recognizer=span.recognizer,
                    category=span.category,
                    validation_status=span.validation_status,
                    metadata=meta,
                )
            )

        elapsed_ms = round((time.perf_counter() - start_time) * 1000, 3)
        degraded = self._nlp_recognizer.enabled and self._nlp_recognizer.status != "loaded"
        return DetectionEngineResult(
            entities=enriched,
            nlp_status=self._nlp_recognizer.status,
            nlp_model=self._nlp_recognizer.model_version,
            degraded=degraded,
            latency_ms=elapsed_ms,
        )
