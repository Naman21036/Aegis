"""Contextual entity recognizers: multilingual cues + optional Presidio/spaCy NER."""

from __future__ import annotations

import logging
import re
from typing import Any

from app.detection.types import (
    DetectionCategory,
    DetectionSpan,
    EntityType,
    ValidationStatus,
)

logger = logging.getLogger(__name__)

# Common Indian cities/states for deterministic baseline location matching (EN + HI + Hinglish)
_INDIAN_LOCATIONS = (
    "Mumbai",
    "Delhi",
    "New Delhi",
    "Bengaluru",
    "Bangalore",
    "Hyderabad",
    "Chennai",
    "Kolkata",
    "Pune",
    "Jaipur",
    "Ahmedabad",
    "Surat",
    "Lucknow",
    "Kanpur",
    "Nagpur",
    "Indore",
    "Bhopal",
    "Patna",
    "Noida",
    "Gurugram",
    "Gurgaon",
    "Chandigarh",
    "Kochi",
    "Maharashtra",
    "Rajasthan",
    "Karnataka",
    "Tamil Nadu",
    "Gujarat",
    "Uttar Pradesh",
    "West Bengal",
    "Kerala",
    "Punjab",
    "Haryana",
    "Bihar",
    "मुंबई",
    "दिल्ली",
    "नई दिल्ली",
    "जयपुर",
    "बेंगलुरु",
    "हैदराबाद",
    "चेन्नई",
    "कोलकाता",
    "पुणे",
    "लखनऊ",
    "अहमदाबाद",
    "नोएडा",
    "गुरुग्राम",
    "पटना",
    "चंडीगढ़",
    "राजस्थान",
    "महाराष्ट्र",
)

_LOCATION_PATTERN = "|".join(
    re.escape(loc) for loc in sorted(_INDIAN_LOCATIONS, key=len, reverse=True)
)
_LOCATION_RE = re.compile(rf"(?<!\w)({_LOCATION_PATTERN})(?!\w)", re.IGNORECASE)

# Multilingual name introducers (English, Hinglish, Hindi Devanagari)
_PERSON_PATTERNS = (
    re.compile(
        r"(?:my name is|i am|name\s*[:\-]|mr\.?|mrs\.?|ms\.?|shri|smt\.?|mera naam|naam\s*[:\-])\s+"
        r"([A-Za-z]{2,24}(?:\s+[A-Za-z]{2,24}){0,2}?)"
        r"(?=\s+(?:and|or|is|was|lives?|residing|from|with|hai|hoon|hun|aur|ka|ki|ke|mein|ko|se)\b|[,।.\n]|$)",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:मेरा नाम|नाम\s*[:\-]?|श्री|श्रीमती)\s+"
        r"([\u0900-\u097F]{2,20}(?:\s+[\u0900-\u097F]{2,20}){0,2}?)"
        r"(?=\s+(?:है|हूं|हूँ|जी|और|का|की|के|रहता|रहती|को|से|ने|मैं)(?:\s|[,।.\n]|$)|[,।.\n]|$)"
    ),
)

# Address cue patterns (EN, Hinglish, Hindi)
_ADDRESS_PATTERNS = (
    re.compile(
        r"(?:address\s*[:\-]|live at|residing at|staying at|pata\s*[:\-]|"
        r"house\s*no\.?|flat\s*no\.?|sector[\s\-]?\d+)\s*"
        r"([^\n।;]{8,80})",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:पता\s*[:\-]?)\s*([^\n।;]{8,80})"
    ),
)

# Stopwords that must not be tagged as Latin person names
_NAME_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "from",
        "with",
        "here",
        "india",
        "yes",
        "not",
        "hai",
        "hoon",
        "hun",
        "mera",
        "meri",
        "my",
        "your",
        "number",
        "please",
        "help",
        "address",
        "city",
    }
)


class MultilingualCueRecognizer:
    """Rule-assisted contextual recognizer covering English, Hindi, and Hinglish."""

    name = "multilingual_context_cue"

    def detect(self, text: str, *, language: str = "auto") -> list[DetectionSpan]:
        results: list[DetectionSpan] = []

        for pattern in _PERSON_PATTERNS:
            for match in pattern.finditer(text):
                candidate = match.group(1).strip()
                tokens = [t.lower() for t in candidate.split()]
                if not tokens or all(t in _NAME_STOPWORDS for t in tokens):
                    continue
                # Trim trailing Hinglish/English copula if matched greedily
                end = match.end(1)
                if candidate.lower().endswith(" hai"):
                    end -= 4
                elif candidate.lower().endswith(" hoon"):
                    end -= 5
                elif candidate.lower().endswith(" hun"):
                    end -= 4
                elif candidate.lower().endswith(" is"):
                    end -= 3
                if end <= match.start(1):
                    continue
                script = (
                    "devanagari"
                    if any("\u0900" <= c <= "\u097f" for c in candidate)
                    else "latin"
                )
                results.append(
                    DetectionSpan(
                        entity_type=EntityType.PERSON,
                        start=match.start(1),
                        end=end,
                        confidence=0.82,
                        recognizer=self.name,
                        category=DetectionCategory.CONTEXTUAL_ENTITY,
                        validation_status=ValidationStatus.CONTEXT_VALIDATED,
                        metadata={"script": script},
                    )
                )

        for match in _LOCATION_RE.finditer(text):
            matched = match.group(1)
            loc_script = (
                "devanagari" if any("\u0900" <= c <= "\u097f" for c in matched) else "latin"
            )
            results.append(
                DetectionSpan(
                    entity_type=EntityType.LOCATION,
                    start=match.start(1),
                    end=match.end(1),
                    confidence=0.80,
                    recognizer=self.name,
                    category=DetectionCategory.CONTEXTUAL_ENTITY,
                    validation_status=ValidationStatus.CONTEXT_VALIDATED,
                    metadata={"script": loc_script},
                )
            )

        for pattern in _ADDRESS_PATTERNS:
            for match in pattern.finditer(text):
                addr = match.group(1).strip(" ,.-")
                if len(addr) < 8:
                    continue
                # Preserve exact offset inside original text
                start = text.find(addr, match.start(1), match.end(1))
                if start == -1:
                    continue
                results.append(
                    DetectionSpan(
                        entity_type=EntityType.ADDRESS,
                        start=start,
                        end=start + len(addr),
                        confidence=0.74,
                        recognizer=self.name,
                        category=DetectionCategory.CONTEXTUAL_ENTITY,
                        validation_status=ValidationStatus.CONTEXT_VALIDATED,
                        metadata={"candidate_only": True},
                    )
                )

        return results


class PresidioSpacyRecognizer:
    """Optional Presidio Analyzer + spaCy NER adapter.

    Loads models once during initialization and never auto-downloads models.
    Gracefully reports unavailability if Presidio or the configured spaCy model
    is not installed locally.
    """

    name = "presidio_spacy_ner"

    def __init__(self, *, model_name: str = "en_core_web_sm", enabled: bool = True) -> None:
        self.model_name = model_name
        self.enabled = enabled
        self._analyzer: Any | None = None
        self.status: str = "disabled" if not enabled else "uninitialized"
        self.model_version: str | None = None

    def load(self) -> None:
        """Load Presidio + spaCy once at application startup."""
        if not self.enabled:
            self.status = "disabled"
            return
        try:
            import spacy
            from presidio_analyzer import AnalyzerEngine
            from presidio_analyzer.nlp_engine import NlpEngineProvider

            nlp_check = spacy.load(self.model_name)
            self.model_version = f"{self.model_name}@{nlp_check.meta.get('version', 'unknown')}"

            configuration = {
                "nlp_engine_name": "spacy",
                "models": [{"lang_code": "en", "model_name": self.model_name}],
            }
            provider = NlpEngineProvider(nlp_configuration=configuration)
            nlp_engine = provider.create_engine()
            self._analyzer = AnalyzerEngine(nlp_engine=nlp_engine, supported_languages=["en"])
            self.status = "loaded"
            logger.info(
                "Loaded Presidio spaCy NLP engine",
                extra={"extra_fields": {"model": self.model_version}},
            )
        except Exception as exc:
            self._analyzer = None
            self.status = "unavailable"
            logger.warning(
                "Optional NLP model unavailable; continuing with deterministic and cue recognizers",
                extra={
                    "extra_fields": {
                        "model_name": self.model_name,
                        "error_type": type(exc).__name__,
                    }
                },
            )

    def detect(self, text: str, *, language: str = "auto") -> list[DetectionSpan]:
        if self._analyzer is None or self.status != "loaded":
            return []
        try:
            raw_results = self._analyzer.analyze(
                text=text,
                language="en",
                entities=["PERSON", "LOCATION"],
            )
        except Exception as exc:
            logger.warning(
                "Presidio NER execution failed",
                extra={"extra_fields": {"error_type": type(exc).__name__}},
            )
            return []

        mapped: list[DetectionSpan] = []
        for item in raw_results:
            entity_type = (
                EntityType.PERSON if item.entity_type == "PERSON" else EntityType.LOCATION
            )
            mapped.append(
                DetectionSpan(
                    entity_type=entity_type,
                    start=int(item.start),
                    end=int(item.end),
                    confidence=float(item.score),
                    recognizer=self.name,
                    category=DetectionCategory.CONTEXTUAL_ENTITY,
                    validation_status=ValidationStatus.UNVALIDATED,
                    metadata={"nlp_model": self.model_version},
                )
            )
        return mapped
