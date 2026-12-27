"""Document-scoped pseudonymization and sanitization (separate from session tokens)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.encryption import (
    build_vault_aad,
    compute_entity_fingerprint,
    encrypt_vault_value,
)
from app.core.exceptions import AppError
from app.detection.engine import DetectionEngine
from app.models.policy import PolicyAction
from app.models.rag import RagDocumentEntity
from app.privacy.policy_engine import (
    PolicyEvaluationContext,
    PolicySnapshot,
    evaluate_entity_policy,
)
from app.vault.key_manager import KeyManager


@dataclass(frozen=True, slots=True)
class DocumentSanitizationResult:
    sanitized_text: str
    entity_types: list[str]
    actions_summary: dict[str, int]
    degraded: bool


async def sanitize_document_text(
    db: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    document_id: uuid.UUID,
    raw_text: str,
    classification: str,
    policy: PolicySnapshot,
    detection_engine: DetectionEngine,
    key_manager: KeyManager,
    language: str = "auto",
) -> DocumentSanitizationResult:
    """Detect PII, enforce policy, and apply document-scoped pseudonymization.

    Never stores plaintext original values outside encrypted `rag_document_entities`.
    """
    detection = detection_engine.detect(raw_text, language=language)
    if not detection.entities:
        return DocumentSanitizationResult(
            sanitized_text=raw_text,
            entity_types=[],
            actions_summary={},
            degraded=detection.degraded,
        )

    policy_ctx = PolicyEvaluationContext(
        tenant_id=tenant_id,
        operation="rag_ingest",
        provider="local_embedding",
        destination="internal_vector_store",
        data_classification=classification,
    )

    entity_types: set[str] = set()
    actions_summary: dict[str, int] = {}
    replacements: list[tuple[int, int, str]] = []
    raw_to_repl: dict[str, str] = {}

    hmac_ver, hmac_key = key_manager.get_active_hmac_key()
    enc_ver, aes_key = key_manager.get_active_encryption_key()

    for span in detection.entities:
        dec = evaluate_entity_policy(
            policy,
            entity_type=span.entity_type.value,
            confidence=span.confidence,
            detection_source=span.recognizer,
            context=policy_ctx,
        )
        actions_summary[dec.action.value] = actions_summary.get(dec.action.value, 0) + 1
        entity_types.add(span.entity_type.value)
        raw_val = raw_text[span.start : span.end]

        if dec.action == PolicyAction.BLOCK:
            raise AppError(
                code="document_policy_blocked",
                message="Document ingestion blocked by tenant privacy policy.",
                status_code=422,
            )
        if dec.action == PolicyAction.REVIEW:
            raise AppError(
                code="document_review_required",
                message="Document requires authorized privacy review before indexing.",
                status_code=403,
            )
        if dec.action == PolicyAction.ALLOW:
            continue
        if dec.action == PolicyAction.MASK:
            repl = f"[{span.entity_type.value}]"
        elif dec.action == PolicyAction.REDACT:
            repl = "[REDACTED]"
        else:
            # Document-scoped pseudonymization (distinct from session namespace)
            fp = compute_entity_fingerprint(
                hmac_key=hmac_key,
                tenant_id=str(tenant_id),
                session_id=f"doc:{document_id}",
                entity_type=span.entity_type.value,
                value=raw_val,
            )
            existing = (
                await db.execute(
                    select(RagDocumentEntity).where(
                        RagDocumentEntity.tenant_id == tenant_id,
                        RagDocumentEntity.document_id == document_id,
                        RagDocumentEntity.entity_type == span.entity_type.value,
                        RagDocumentEntity.entity_fingerprint == fp,
                        RagDocumentEntity.hmac_key_version == hmac_ver,
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                repl = existing.token
            else:
                cnt = int(
                    (
                        await db.execute(
                            select(func.count(RagDocumentEntity.id)).where(
                                RagDocumentEntity.tenant_id == tenant_id,
                                RagDocumentEntity.document_id == document_id,
                                RagDocumentEntity.entity_type == span.entity_type.value,
                            )
                        )
                    ).scalar_one()
                    or 0
                )
                token = f"DOC_{span.entity_type.value}_{cnt + 1:03d}"
                aad = build_vault_aad(
                    tenant_id=str(tenant_id),
                    session_id=f"doc:{document_id}",
                    entity_type=span.entity_type.value,
                    token=token,
                    key_version=enc_ver,
                )
                enc = encrypt_vault_value(aes_key=aes_key, plaintext=raw_val, aad=aad)
                db.add(
                    RagDocumentEntity(
                        tenant_id=tenant_id,
                        document_id=document_id,
                        entity_type=span.entity_type.value,
                        token=token,
                        entity_fingerprint=fp,
                        hmac_key_version=hmac_ver,
                        ciphertext=enc.ciphertext,
                        nonce=enc.nonce,
                        encryption_key_version=enc_ver,
                    )
                )
                await db.flush()
                repl = token

        raw_to_repl[raw_val] = repl
        replacements.append((span.start, span.end, repl))

    sanitized = raw_text
    for start, end, repl in sorted(replacements, key=lambda i: i[0], reverse=True):
        sanitized = sanitized[:start] + repl + sanitized[end:]

    # Propagate doc-scoped tokens to unintroduced repeats across chunks
    for raw_val, repl in sorted(raw_to_repl.items(), key=lambda kv: len(kv[0]), reverse=True):
        if len(raw_val.strip()) >= 4 and raw_val in sanitized:
            sanitized = sanitized.replace(raw_val, repl)

    return DocumentSanitizationResult(
        sanitized_text=sanitized,
        entity_types=sorted(entity_types),
        actions_summary=actions_summary,
        degraded=detection.degraded,
    )
