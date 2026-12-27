"""AI Privacy Gateway orchestrator integrating Phase 2–5 controls."""

from __future__ import annotations

import logging
import time
import uuid
from typing import Any, Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import LineageTracker, record_audit_event
from app.core.exceptions import AppError
from app.core.logging import correlation_id_ctx
from app.core.observability import (
    GATEWAY_REQUESTS_TOTAL,
    POLICY_ACTIONS_TOTAL,
    PROVIDER_ERRORS_TOTAL,
    STAGE_LATENCY_SECONDS,
    tracer,
)
from app.gateway.normalizer import normalize_messages
from app.gateway.outbound_inspector import inspect_outbound_payload
from app.gateway.providers.base import LLMProviderAdapter, ProviderError
from app.gateway.response_scanner import scan_provider_response
from app.gateway.types import (
    GatewayResult,
    NormalizedMessage,
    NormalizedToolCall,
    NormalizedToolFunction,
    ProviderRequest,
)
from app.models.policy import PolicyAction
from app.privacy.policy_engine import PolicyEvaluationContext, evaluate_entity_policy
from app.services.policy_service import resolve_active_policy
from app.services.provider_governance import (
    enforce_provider_governance,
    get_or_create_provider_config,
)
from app.session.isolation import require_active_owned_session
from app.session.manager import SessionPrivacyManager
from app.vault.key_manager import KeyConfigurationError

logger = logging.getLogger(__name__)


class AIGatewayOrchestrator:
    """Enforces governance, policies, detection, tokenization, lineage, and audit."""

    def __init__(
        self,
        *,
        session_privacy_manager: SessionPrivacyManager,
        provider_adapter: LLMProviderAdapter,
        default_provider: str = "mistral",
        default_model: str = "mistral-small-latest",
        max_messages: int = 50,
        max_total_chars: int = 50_000,
        response_pii_action: Literal["redact", "block"] = "redact",
    ) -> None:
        self.privacy = session_privacy_manager
        self.provider = provider_adapter
        self.default_provider = default_provider
        self.default_model = default_model
        self.max_messages = max_messages
        self.max_total_chars = max_total_chars
        self.response_pii_action = response_pii_action

    async def process_chat_completion(
        self,
        db: AsyncSession,
        *,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
        external_user_ref: str,
        raw_messages: list[dict[str, Any]],
        provider_name: str | None = None,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        language: str = "auto",
        policy_id: uuid.UUID | None = None,
        data_classification: str = "internal",
        operation: str = "chat_completion",
    ) -> GatewayResult:
        start_time = time.perf_counter()
        request_id = correlation_id_ctx.get() or str(uuid.uuid4())
        selected_provider = (provider_name or self.default_provider).lower()
        selected_model = model or self.default_model
        lineage = LineageTracker(tenant_id=tenant_id, request_id=request_id)

        with tracer.start_as_current_span("gateway.chat_completion") as root_span:
            root_span.set_attribute("dpdp.provider", selected_provider)
            root_span.set_attribute("dpdp.operation", operation)

            lineage.record(
                "request_received",
                safe_metadata={"provider": selected_provider, "operation": operation},
            )

            if selected_provider != self.provider.name:
                lineage.record(
                    "provider_validation",
                    status="failed",
                    failure_category="unsupported_provider",
                )
                await self._persist_failure(
                    db,
                    lineage,
                    tenant_id=tenant_id,
                    request_id=request_id,
                    user_ref=external_user_ref,
                    session_id=session_id,
                    provider=selected_provider,
                    model=selected_model,
                    operation=operation,
                    outcome="blocked",
                    reason_category="unsupported_provider",
                    start_time=start_time,
                )
                raise AppError(
                    code="unsupported_provider",
                    message="Requested LLM provider is not configured.",
                    status_code=422,
                )

            # Step 2: Session ownership, status, and expiry verification
            session_obj, _ = await require_active_owned_session(
                db,
                tenant_id=tenant_id,
                session_id=session_id,
                external_user_ref=external_user_ref,
            )
            lineage.record("session_validated")

            # Provider Governance enforcement (Phase 5)
            provider_cfg = await get_or_create_provider_config(
                db, tenant_id=tenant_id, provider_name=selected_provider
            )
            try:
                enforce_provider_governance(
                    provider_cfg,
                    data_classification=data_classification,
                    requires_vision=False,
                )
            except AppError as exc:
                lineage.record(
                    "provider_governance_checked",
                    status="blocked",
                    failure_category=exc.code,
                )
                await self._persist_failure(
                    db,
                    lineage,
                    tenant_id=tenant_id,
                    request_id=request_id,
                    user_ref=external_user_ref,
                    session_id=session_id,
                    provider=selected_provider,
                    model=selected_model,
                    provider_config_version=provider_cfg.config_version,
                    operation=operation,
                    outcome="blocked",
                    reason_category=exc.code,
                    start_time=start_time,
                )
                raise
            lineage.record(
                "provider_governance_checked",
                safe_metadata={
                    "provider_config_version": provider_cfg.config_version,
                    "retention_status": provider_cfg.retention_status,
                },
            )

            # Step 3 & 4: Request validation & full conversation normalization
            normalized_messages = normalize_messages(
                raw_messages,
                max_messages=self.max_messages,
                max_total_chars=self.max_total_chars,
            )

            # Resolve active tenant policy (fail closed if invalid/inactive)
            policy_snapshot = await resolve_active_policy(
                db, tenant_id=tenant_id, policy_id=policy_id, auto_create_default=True
            )
            policy_ctx = PolicyEvaluationContext(
                tenant_id=tenant_id,
                operation=operation,
                provider=selected_provider,
                model=selected_model,
                destination="external",
                data_classification=data_classification,
                user_ref=external_user_ref,
                session_id=session_id,
            )

            sanitized_messages: list[NormalizedMessage] = []
            known_originals: set[str] = set()
            original_to_replacement: dict[str, str] = {}
            entity_types: set[str] = set()
            actions_summary: dict[str, int] = {}
            total_detections = 0
            degraded = False

            try:
                t_det = time.perf_counter()
                for msg in normalized_messages:
                    sanitized_content, msg_degraded = await self._transform_text(
                        db,
                        text=msg.content,
                        tenant_id=tenant_id,
                        session_id=session_id,
                        expires_at=session_obj.expires_at,
                        language=language,
                        policy_snapshot=policy_snapshot,
                        policy_ctx=policy_ctx,
                        known_originals=known_originals,
                        original_to_replacement=original_to_replacement,
                        entity_types=entity_types,
                        actions_summary=actions_summary,
                    )
                    degraded = degraded or msg_degraded

                    sanitized_tcs: list[NormalizedToolCall] = []
                    for tc in msg.tool_calls:
                        sanitized_args, arg_degraded = await self._transform_text(
                            db,
                            text=tc.function.arguments,
                            tenant_id=tenant_id,
                            session_id=session_id,
                            expires_at=session_obj.expires_at,
                            language=language,
                            policy_snapshot=policy_snapshot,
                            policy_ctx=policy_ctx,
                            known_originals=known_originals,
                            original_to_replacement=original_to_replacement,
                            entity_types=entity_types,
                            actions_summary=actions_summary,
                        )
                        degraded = degraded or arg_degraded
                        sanitized_tcs.append(
                            NormalizedToolCall(
                                id=tc.id,
                                type=tc.type,
                                function=NormalizedToolFunction(
                                    name=tc.function.name,
                                    arguments=sanitized_args,
                                ),
                            )
                        )

                    sanitized_messages.append(
                        NormalizedMessage(
                            role=msg.role,
                            content=sanitized_content,
                            name=msg.name,
                            tool_call_id=msg.tool_call_id,
                            tool_calls=sanitized_tcs,
                        )
                    )

                total_detections = sum(actions_summary.values())
                STAGE_LATENCY_SECONDS.labels(stage="detect_policy_transform").observe(
                    time.perf_counter() - t_det
                )

                # Propagate replacements to unintroduced repeats in earlier/later turns
                if original_to_replacement:
                    ordered = sorted(
                        original_to_replacement.items(),
                        key=lambda kv: len(kv[0]),
                        reverse=True,
                    )
                    for msg in sanitized_messages:
                        for raw_val, repl in ordered:
                            if len(raw_val.strip()) >= 4 and raw_val in msg.content:
                                msg.content = msg.content.replace(raw_val, repl)
                            for tc in msg.tool_calls:
                                if (
                                    len(raw_val.strip()) >= 4
                                    and raw_val in tc.function.arguments
                                ):
                                    tc.function.arguments = tc.function.arguments.replace(
                                        raw_val, repl
                                    )

                await db.commit()
            except AppError as exc:
                lineage.record(
                    "policy_evaluated",
                    status="blocked",
                    policy_id=policy_snapshot.policy_id,
                    policy_version=policy_snapshot.version,
                    failure_category=exc.code,
                )
                await self._persist_failure(
                    db,
                    lineage,
                    tenant_id=tenant_id,
                    request_id=request_id,
                    user_ref=external_user_ref,
                    session_id=session_id,
                    policy_id=policy_snapshot.policy_id,
                    policy_version=policy_snapshot.version,
                    provider=selected_provider,
                    model=selected_model,
                    provider_config_version=provider_cfg.config_version,
                    operation=operation,
                    entity_types=sorted(entity_types),
                    entity_count=total_detections,
                    actions_summary=actions_summary,
                    outcome="blocked",
                    reason_category=exc.code,
                    start_time=start_time,
                )
                raise
            except KeyConfigurationError as exc:
                await self._persist_failure(
                    db,
                    lineage,
                    tenant_id=tenant_id,
                    request_id=request_id,
                    user_ref=external_user_ref,
                    session_id=session_id,
                    policy_id=policy_snapshot.policy_id,
                    policy_version=policy_snapshot.version,
                    provider=selected_provider,
                    model=selected_model,
                    provider_config_version=provider_cfg.config_version,
                    operation=operation,
                    outcome="error",
                    reason_category="vault_unavailable",
                    start_time=start_time,
                )
                raise AppError(
                    code="vault_unavailable",
                    message="Mandatory privacy vault is not configured.",
                    status_code=503,
                ) from exc
            except Exception as exc:
                await self._persist_failure(
                    db,
                    lineage,
                    tenant_id=tenant_id,
                    request_id=request_id,
                    user_ref=external_user_ref,
                    session_id=session_id,
                    policy_id=policy_snapshot.policy_id,
                    policy_version=policy_snapshot.version,
                    provider=selected_provider,
                    model=selected_model,
                    provider_config_version=provider_cfg.config_version,
                    operation=operation,
                    outcome="error",
                    reason_category="privacy_pipeline_failure",
                    start_time=start_time,
                )
                raise AppError(
                    code="privacy_inspection_failed",
                    message="Mandatory privacy inspection failed; request was not forwarded.",
                    status_code=503,
                ) from exc

            lineage.record(
                "pii_detection_completed",
                safe_metadata={"entity_count": total_detections, "degraded": degraded},
            )
            lineage.record(
                "policy_evaluated",
                policy_id=policy_snapshot.policy_id,
                policy_version=policy_snapshot.version,
                safe_metadata={"actions_summary": dict(actions_summary)},
            )
            lineage.record("privacy_transformation_applied")

            # Final fail-closed outbound inspection
            outbound_check = inspect_outbound_payload(
                sanitized_messages,
                known_originals=known_originals,
                detection_engine=self.privacy.detection_engine,
            )
            if not outbound_check.safe:
                lineage.record(
                    "outbound_inspection_completed",
                    status="blocked",
                    policy_id=policy_snapshot.policy_id,
                    policy_version=policy_snapshot.version,
                    failure_category=outbound_check.reason_code,
                )
                await self._persist_failure(
                    db,
                    lineage,
                    tenant_id=tenant_id,
                    request_id=request_id,
                    user_ref=external_user_ref,
                    session_id=session_id,
                    policy_id=policy_snapshot.policy_id,
                    policy_version=policy_snapshot.version,
                    provider=selected_provider,
                    model=selected_model,
                    provider_config_version=provider_cfg.config_version,
                    operation=operation,
                    entity_types=sorted(entity_types | set(outbound_check.leaked_entity_types)),
                    entity_count=total_detections,
                    actions_summary=actions_summary,
                    outcome="blocked",
                    reason_category=outbound_check.reason_code,
                    start_time=start_time,
                )
                raise AppError(
                    code="outbound_inspection_failed",
                    message="Outbound payload failed mandatory privacy check; request blocked.",
                    status_code=503,
                )
            lineage.record("outbound_inspection_completed")

            # Provider invocation
            lineage.record(
                "provider_request_initiated",
                safe_metadata={"provider": selected_provider, "model": selected_model},
            )
            t_prov = time.perf_counter()
            try:
                provider_resp = await self.provider.complete(
                    ProviderRequest(
                        provider=selected_provider,
                        model=selected_model,
                        messages=sanitized_messages,
                        temperature=temperature,
                        max_tokens=max_tokens,
                    )
                )
            except ProviderError as exc:
                PROVIDER_ERRORS_TOTAL.labels(
                    provider=selected_provider, category=exc.category
                ).inc()
                lineage.record(
                    "provider_response_received",
                    status="failed",
                    failure_category=exc.category,
                )
                await self._persist_failure(
                    db,
                    lineage,
                    tenant_id=tenant_id,
                    request_id=request_id,
                    user_ref=external_user_ref,
                    session_id=session_id,
                    policy_id=policy_snapshot.policy_id,
                    policy_version=policy_snapshot.version,
                    provider=selected_provider,
                    model=selected_model,
                    provider_config_version=provider_cfg.config_version,
                    operation=operation,
                    entity_types=sorted(entity_types),
                    entity_count=total_detections,
                    actions_summary=actions_summary,
                    outcome="error",
                    reason_category=exc.category,
                    start_time=start_time,
                )
                raise AppError(
                    code=exc.category,
                    message=exc.message,
                    status_code=exc.status_code,
                ) from exc
            STAGE_LATENCY_SECONDS.labels(stage="provider").observe(time.perf_counter() - t_prov)
            lineage.record("provider_response_received")

            # Response scanning
            t_scan = time.perf_counter()
            scan_result = scan_provider_response(
                provider_resp.message,
                detection_engine=self.privacy.detection_engine,
                known_originals=known_originals,
                action=self.response_pii_action,
            )
            STAGE_LATENCY_SECONDS.labels(stage="response_scan").observe(
                time.perf_counter() - t_scan
            )
            lineage.record(
                "response_inspection_completed",
                status="blocked" if scan_result.outcome == "blocked" else "completed",
                safe_metadata={"scan_outcome": scan_result.outcome},
            )

            elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
            if scan_result.outcome == "blocked":
                await self._persist_failure(
                    db,
                    lineage,
                    tenant_id=tenant_id,
                    request_id=request_id,
                    user_ref=external_user_ref,
                    session_id=session_id,
                    policy_id=policy_snapshot.policy_id,
                    policy_version=policy_snapshot.version,
                    provider=provider_resp.provider,
                    model=provider_resp.model,
                    provider_config_version=provider_cfg.config_version,
                    operation=operation,
                    entity_types=sorted(entity_types | set(scan_result.detected_types)),
                    entity_count=total_detections,
                    actions_summary=actions_summary,
                    outcome="blocked",
                    reason_category="response_pii_blocked",
                    start_time=start_time,
                )
                raise AppError(
                    code="response_blocked",
                    message="Provider response contained prohibited sensitive information.",
                    status_code=422,
                )

            if scan_result.redaction_count > 0:
                actions_summary["RESPONSE_REDACT"] = (
                    actions_summary.get("RESPONSE_REDACT", 0) + scan_result.redaction_count
                )

            outcome = (
                "sanitized"
                if (total_detections > 0 or scan_result.redaction_count > 0)
                else "allowed"
            )
            lineage.record("final_response_returned", safe_metadata={"outcome": outcome})
            await lineage.flush(db)

            await record_audit_event(
                db,
                tenant_id=tenant_id,
                request_id=request_id,
                user_ref=external_user_ref,
                session_id=session_id,
                policy_id=policy_snapshot.policy_id,
                policy_version=policy_snapshot.version,
                provider=provider_resp.provider,
                model=provider_resp.model,
                provider_config_version=provider_cfg.config_version,
                operation=operation,
                entity_types=sorted(entity_types | set(scan_result.detected_types)),
                entity_count=total_detections,
                actions_summary=actions_summary,
                outcome=outcome,
                execution_status="completed",
                latency_ms=elapsed_ms,
            )

            GATEWAY_REQUESTS_TOTAL.labels(outcome=outcome, provider=provider_resp.provider).inc()
            STAGE_LATENCY_SECONDS.labels(stage="end_to_end").observe(elapsed_ms / 1000.0)

            logger.info(
                "AI gateway request processed",
                extra={
                    "extra_fields": {
                        "event": "ai_gateway_request",
                        "tenant_id": str(tenant_id),
                        "session_id": str(session_id),
                        "provider": provider_resp.provider,
                        "model": provider_resp.model,
                        "policy_version": policy_snapshot.version,
                        "entity_types": sorted(entity_types),
                        "detection_count": total_detections,
                        "outcome": outcome,
                        "latency_ms": elapsed_ms,
                    }
                },
            )

            return GatewayResult(
                request_id=request_id,
                session_id=str(session_id),
                provider=provider_resp.provider,
                model=provider_resp.model,
                message=scan_result.message,
                finish_reason=provider_resp.finish_reason,
                outcome=outcome,
                entities_detected=total_detections,
                entity_types=sorted(entity_types),
                actions_summary=actions_summary,
                response_scan_outcome=scan_result.outcome,
                degraded=degraded,
                latency_ms=elapsed_ms,
                usage=provider_resp.usage,
                policy_id=str(policy_snapshot.policy_id),
                policy_version=policy_snapshot.version,
                provider_config_version=provider_cfg.config_version,
            )

    async def _transform_text(
        self,
        db: AsyncSession,
        *,
        text: str,
        tenant_id: uuid.UUID,
        session_id: uuid.UUID,
        expires_at: Any,
        language: str,
        policy_snapshot: Any,
        policy_ctx: PolicyEvaluationContext,
        known_originals: set[str],
        original_to_replacement: dict[str, str],
        entity_types: set[str],
        actions_summary: dict[str, int],
    ) -> tuple[str, bool]:
        if not text:
            return "", False

        detection = self.privacy.detection_engine.detect(text, language=language)
        if not detection.entities:
            return text, detection.degraded

        replacements: list[tuple[int, int, str]] = []
        for span in detection.entities:
            decision = evaluate_entity_policy(
                policy_snapshot,
                entity_type=span.entity_type.value,
                confidence=span.confidence,
                detection_source=span.recognizer,
                context=policy_ctx,
            )
            POLICY_ACTIONS_TOTAL.labels(action=decision.action.value).inc()
            actions_summary[decision.action.value] = (
                actions_summary.get(decision.action.value, 0) + 1
            )
            entity_types.add(span.entity_type.value)

            raw_val = text[span.start : span.end]

            if decision.action == PolicyAction.BLOCK:
                raise AppError(
                    code="policy_blocked",
                    message="Request blocked by tenant privacy policy.",
                    status_code=422,
                )
            if decision.action == PolicyAction.REVIEW:
                raise AppError(
                    code="policy_review_required",
                    message="Request requires authorized privacy review before external egress.",
                    status_code=403,
                )
            if decision.action == PolicyAction.ALLOW:
                continue
            if decision.action == PolicyAction.MASK:
                repl = f"[{span.entity_type.value}]"
            elif decision.action == PolicyAction.REDACT:
                repl = "[REDACTED]"
            else:
                entity_obj, _ = await self.privacy.registry.register_or_get(
                    db,
                    tenant_id=tenant_id,
                    session_id=session_id,
                    entity_type=span.entity_type.value,
                    original_value=raw_val,
                    confidence=span.confidence,
                    expires_at=expires_at,
                )
                repl = entity_obj.token

            known_originals.add(raw_val)
            original_to_replacement[raw_val] = repl
            replacements.append((span.start, span.end, repl))

        sanitized = text
        for start, end, repl in sorted(replacements, key=lambda item: item[0], reverse=True):
            sanitized = sanitized[:start] + repl + sanitized[end:]
        return sanitized, detection.degraded

    async def _persist_failure(
        self,
        db: AsyncSession,
        lineage: LineageTracker,
        *,
        tenant_id: uuid.UUID,
        request_id: str,
        user_ref: str,
        session_id: uuid.UUID,
        provider: str,
        model: str,
        operation: str,
        outcome: str,
        reason_category: str | None,
        start_time: float,
        policy_id: uuid.UUID | None = None,
        policy_version: int | None = None,
        provider_config_version: int | None = None,
        entity_types: list[str] | None = None,
        entity_count: int = 0,
        actions_summary: dict[str, int] | None = None,
    ) -> None:
        elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
        await lineage.flush(db)
        await record_audit_event(
            db,
            tenant_id=tenant_id,
            request_id=request_id,
            user_ref=user_ref,
            session_id=session_id,
            policy_id=policy_id,
            policy_version=policy_version,
            provider=provider,
            model=model,
            provider_config_version=provider_config_version,
            operation=operation,
            entity_types=entity_types or [],
            entity_count=entity_count,
            actions_summary=actions_summary or {},
            outcome=outcome,
            reason_category=reason_category,
            execution_status="failed" if outcome == "error" else "blocked",
            latency_ms=elapsed_ms,
        )
        GATEWAY_REQUESTS_TOTAL.labels(outcome=outcome, provider=provider).inc()
        STAGE_LATENCY_SECONDS.labels(stage="end_to_end").observe(elapsed_ms / 1000.0)
