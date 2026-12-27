"""Provider governance enforcement and controlled live verification (Phase 5)."""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, ForbiddenError
from app.gateway.providers.base import (
    LLMProviderAdapter,
    ProviderAuthError,
    ProviderError,
    ProviderRateLimitError,
    ProviderServerError,
    ProviderTimeoutError,
)
from app.gateway.types import NormalizedMessage, ProviderRequest
from app.models.provider_governance import (
    ProviderConfiguration,
    ProviderVerification,
    RetentionStatus,
)

EXTERNAL_PROVIDER_WARNING = (
    "Sanitized requests sent to an external provider leave the self-hosted perimeter. "
    "DPDP Shield cannot guarantee deletion from provider-side internal logs or backups."
)


async def get_or_create_provider_config(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    provider_name: str,
    default_enabled: bool = True,
    default_approved: bool = True,
) -> ProviderConfiguration:
    pname = provider_name.lower()
    existing = (
        await db.execute(
            select(ProviderConfiguration).where(
                ProviderConfiguration.tenant_id == tenant_id,
                ProviderConfiguration.provider_name == pname,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    config = ProviderConfiguration(
        tenant_id=tenant_id,
        provider_name=pname,
        enabled=default_enabled,
        approved=default_approved,
        supported_classifications=["public", "internal", "confidential"],
        supports_vision=False,
        retention_status=RetentionStatus.UNKNOWN.value,
        retention_notes=(
            "Retention terms have not yet been verified against official provider documentation "
            "or a signed contractual DPA."
        ),
        external_processing_acknowledged=False,
        config_version=1,
        updated_by="system",
    )
    db.add(config)
    await db.commit()
    await db.refresh(config)
    return config


async def update_provider_config(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    provider_name: str,
    actor: str,
    enabled: bool | None = None,
    approved: bool | None = None,
    supported_classifications: list[str] | None = None,
    supports_vision: bool | None = None,
    retention_status: RetentionStatus | None = None,
    retention_notes: str | None = None,
    external_processing_acknowledged: bool | None = None,
) -> ProviderConfiguration:
    config = await get_or_create_provider_config(
        db, tenant_id=tenant_id, provider_name=provider_name
    )
    if enabled is not None:
        config.enabled = enabled
    if approved is not None:
        config.approved = approved
    if supported_classifications is not None:
        config.supported_classifications = [c.lower() for c in supported_classifications]
    if supports_vision is not None:
        config.supports_vision = supports_vision
    if retention_status is not None:
        config.retention_status = retention_status.value
    if retention_notes is not None:
        config.retention_notes = retention_notes
    if external_processing_acknowledged is not None:
        config.external_processing_acknowledged = external_processing_acknowledged

    config.config_version += 1
    config.updated_by = actor
    config.updated_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(config)
    return config


def enforce_provider_governance(
    config: ProviderConfiguration,
    *,
    data_classification: str,
    requires_vision: bool = False,
) -> None:
    """Deterministically enforce provider enablement, approval, classification, and modality."""
    if not config.enabled:
        raise ForbiddenError("Configured external provider is disabled for this tenant.")
    if not config.approved:
        raise ForbiddenError("Configured external provider is not approved for this tenant.")
    allowed_classes = {c.lower() for c in (config.supported_classifications or [])}
    if data_classification.lower() not in allowed_classes:
        raise ForbiddenError(
            "External processing is blocked for this data classification under provider governance."
        )
    if requires_vision and not config.supports_vision:
        raise AppError(
            code="unsupported_modality",
            message="Configured model/provider does not have vision modality enabled.",
            status_code=422,
        )


async def verify_provider_live(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    provider_adapter: LLMProviderAdapter,
    model: str,
    verified_by: str,
) -> ProviderVerification:
    """Controlled opt-in live verification using a synthetic prompt (zero real PII).

    Never logs or returns API credentials. A successful connectivity check does NOT
    establish zero provider retention or logging.
    """
    config = await get_or_create_provider_config(
        db, tenant_id=tenant_id, provider_name=provider_adapter.name
    )
    start = time.perf_counter()
    status_label = "ok"
    error_category: str | None = None

    synthetic_req = ProviderRequest(
        provider=provider_adapter.name,
        model=model,
        messages=[
            NormalizedMessage(
                role="user",
                content="Connectivity check: reply with the single word OK.",
            )
        ],
        max_tokens=8,
        temperature=0.0,
    )

    try:
        resp = await provider_adapter.complete(synthetic_req)
        if not resp.message.content.strip():
            status_label = "malformed_response"
            error_category = "empty_completion"
    except ProviderAuthError:
        status_label = "auth_error"
        error_category = "provider_auth_error"
    except ProviderRateLimitError:
        status_label = "rate_limited"
        error_category = "provider_rate_limited"
    except ProviderTimeoutError:
        status_label = "network_error"
        error_category = "provider_timeout"
    except ProviderServerError as exc:
        status_label = "server_error"
        error_category = exc.category
    except ProviderError as exc:
        status_label = "not_configured" if exc.category == "provider_not_configured" else "error"
        error_category = exc.category
    except Exception:
        status_label = "network_error"
        error_category = "unexpected_provider_error"

    latency_ms = round((time.perf_counter() - start) * 1000, 2)
    now = datetime.now(UTC)

    record = ProviderVerification(
        tenant_id=tenant_id,
        provider_name=provider_adapter.name,
        model=model,
        status=status_label,
        latency_ms=latency_ms,
        error_category=error_category,
        verified_by=verified_by,
        verified_at=now,
    )
    db.add(record)
    if status_label == "ok":
        config.last_verified_at = now
    await db.commit()
    await db.refresh(record)
    return record
