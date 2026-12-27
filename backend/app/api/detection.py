"""Authenticated PII detection endpoint (POST /v1/detect, Phase 2)."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, status

from app.api.deps import get_app_settings, get_detection_engine, require_scope
from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.logging import correlation_id_ctx
from app.detection.engine import DetectionEngine
from app.schemas.detection import (
    DetectedEntityResponse,
    DetectRequest,
    DetectResponse,
)
from app.services.auth_service import AuthenticatedTenant

logger = logging.getLogger(__name__)
router = APIRouter(tags=["detection"])


@router.post("/detect", response_model=DetectResponse)
async def detect_pii(
    payload: DetectRequest,
    tenant: AuthenticatedTenant = Depends(require_scope("pii:detect")),  # noqa: B008
    engine: DetectionEngine = Depends(get_detection_engine),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
) -> DetectResponse:
    """Detect Indian PII entities without masking, tokenization, or LLM calls."""
    if len(payload.text) > settings.max_detect_text_chars:
        raise AppError(
            code="text_too_large",
            message="Input text exceeds maximum allowed length for detection.",
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
        )

    result = engine.detect(
        payload.text,
        language=payload.language,
        entity_types=payload.entity_types,
        min_confidence=payload.min_confidence,
    )

    # Privacy-safe log: counts, types, and latency only — never raw text or values
    logger.info(
        "PII detection completed",
        extra={
            "extra_fields": {
                "tenant_id": str(tenant.tenant_id),
                "entity_count": len(result.entities),
                "entity_types": sorted({e.entity_type.value for e in result.entities}),
                "language": payload.language,
                "nlp_status": result.nlp_status,
                "degraded": result.degraded,
                "latency_ms": result.latency_ms,
            }
        },
    )

    return DetectResponse(
        request_id=correlation_id_ctx.get(),
        entities=[DetectedEntityResponse(**span.to_dict()) for span in result.entities],
        nlp_status=result.nlp_status,
        nlp_model=result.nlp_model,
        degraded=result.degraded,
        latency_ms=result.latency_ms,
    )
