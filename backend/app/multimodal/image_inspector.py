"""Fail-closed image validation, metadata inspection, OCR, and policy evaluation."""

from __future__ import annotations

import io
from typing import Literal

from PIL import Image, UnidentifiedImageError

from app.core.observability import MULTIMODAL_INSPECTIONS_TOTAL
from app.detection.engine import DetectionEngine
from app.models.policy import PolicyAction
from app.multimodal.base import MediaInspectionResult, OcrEngine
from app.privacy.policy_engine import (
    PolicyEvaluationContext,
    PolicySnapshot,
    evaluate_entity_policy,
)

_ALLOWED_IMAGE_FORMATS: dict[str, str] = {
    "PNG": "image/png",
    "JPEG": "image/jpeg",
    "WEBP": "image/webp",
}


class ImagePrivacyInspector:
    """Validates actual image content, runs pluggable OCR, detects PII, and enforces policy.

    If OCR is unavailable or fails, returns safe=False (fail closed) so uninspected
    images are NEVER silently forwarded to an external LLM provider.
    """

    def __init__(
        self,
        *,
        detection_engine: DetectionEngine,
        ocr_engine: OcrEngine | None = None,
        max_bytes: int = 5 * 1024 * 1024,
    ) -> None:
        self.detection_engine = detection_engine
        self.ocr_engine = ocr_engine
        self.max_bytes = max_bytes

    def inspect_bytes(
        self,
        data: bytes,
        *,
        declared_mime: str | None = None,
        policy: PolicySnapshot,
        context: PolicyEvaluationContext,
    ) -> MediaInspectionResult:
        if not data:
            MULTIMODAL_INSPECTIONS_TOTAL.labels(modality="image", outcome="invalid").inc()
            return MediaInspectionResult(
                safe=False,
                modality="image",
                decision="reject",
                reason="empty_media",
            )
        if len(data) > self.max_bytes:
            MULTIMODAL_INSPECTIONS_TOTAL.labels(modality="image", outcome="oversized").inc()
            return MediaInspectionResult(
                safe=False,
                modality="image",
                decision="reject",
                reason="media_too_large",
            )

        try:
            with Image.open(io.BytesIO(data)) as img:
                img.verify()
            with Image.open(io.BytesIO(data)) as img:
                fmt = (img.format or "").upper()
                width, height = img.size
                has_metadata = bool(img.info.get("exif") or len(img.getexif()) > 0)
        except (UnidentifiedImageError, OSError, SyntaxError):
            MULTIMODAL_INSPECTIONS_TOTAL.labels(modality="image", outcome="invalid").inc()
            return MediaInspectionResult(
                safe=False,
                modality="image",
                decision="reject",
                reason="invalid_image_format",
            )

        actual_mime = _ALLOWED_IMAGE_FORMATS.get(fmt)
        if actual_mime is None:
            MULTIMODAL_INSPECTIONS_TOTAL.labels(modality="image", outcome="unsupported").inc()
            return MediaInspectionResult(
                safe=False,
                modality="image",
                decision="reject",
                reason="unsupported_image_format",
            )

        if declared_mime is not None:
            clean_declared = declared_mime.split(";", 1)[0].strip().lower()
            if clean_declared and clean_declared != actual_mime:
                MULTIMODAL_INSPECTIONS_TOTAL.labels(modality="image", outcome="mime_mismatch").inc()
                return MediaInspectionResult(
                    safe=False,
                    modality="image",
                    mime_type=actual_mime,
                    width=width,
                    height=height,
                    has_metadata=has_metadata,
                    decision="reject",
                    reason="mime_type_mismatch",
                )

        if self.ocr_engine is None:
            MULTIMODAL_INSPECTIONS_TOTAL.labels(modality="image", outcome="ocr_unavailable").inc()
            return MediaInspectionResult(
                safe=False,
                modality="image",
                mime_type=actual_mime,
                width=width,
                height=height,
                has_metadata=has_metadata,
                ocr_status="unavailable",
                decision="reject",
                reason="ocr_inspection_unavailable",
            )

        try:
            extracted_text = self.ocr_engine.extract_text(data)
        except Exception:
            MULTIMODAL_INSPECTIONS_TOTAL.labels(modality="image", outcome="ocr_failed").inc()
            return MediaInspectionResult(
                safe=False,
                modality="image",
                mime_type=actual_mime,
                width=width,
                height=height,
                has_metadata=has_metadata,
                ocr_status="failed",
                decision="reject",
                reason="ocr_inspection_failed",
            )

        detection = self.detection_engine.detect(extracted_text, language="auto")
        found_types = sorted({e.entity_type.value for e in detection.entities})
        blocking_actions: set[PolicyAction] = {
            PolicyAction.BLOCK,
            PolicyAction.REVIEW,
            PolicyAction.REDACT,
            PolicyAction.MASK,
            PolicyAction.TOKENIZE,
        }

        for span in detection.entities:
            dec = evaluate_entity_policy(
                policy,
                entity_type=span.entity_type.value,
                confidence=span.confidence,
                detection_source=span.recognizer,
                context=context,
            )
            if dec.action in blocking_actions:
                MULTIMODAL_INSPECTIONS_TOTAL.labels(modality="image", outcome="blocked_pii").inc()
                return MediaInspectionResult(
                    safe=False,
                    modality="image",
                    mime_type=actual_mime,
                    width=width,
                    height=height,
                    has_metadata=has_metadata,
                    ocr_status="completed",
                    extracted_entity_types=found_types,
                    decision="reject",
                    reason="image_contains_protected_pii",
                )

        MULTIMODAL_INSPECTIONS_TOTAL.labels(modality="image", outcome="allowed").inc()
        return MediaInspectionResult(
            safe=True,
            modality="image",
            mime_type=actual_mime,
            width=width,
            height=height,
            has_metadata=has_metadata,
            ocr_status="completed",
            extracted_entity_types=found_types,
            decision="allow",
            reason=None,
        )


def classify_media_outcome(result: MediaInspectionResult) -> Literal["allow", "reject"]:
    return "allow" if result.safe else "reject"
