"""Privacy-protected chat completion endpoint (POST /v1/chat/completions, Phase 4)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db_session, get_gateway_orchestrator, require_scope
from app.gateway.orchestrator import AIGatewayOrchestrator
from app.schemas.chat import (
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatMessageResponse,
    ChatToolCall,
    ChatToolFunction,
    PrivacyMetadata,
)
from app.services.auth_service import AuthenticatedTenant

router = APIRouter(tags=["gateway"])


@router.post("/chat/completions", response_model=ChatCompletionResponse)
async def chat_completions_endpoint(
    payload: ChatCompletionRequest,
    tenant: AuthenticatedTenant = Depends(require_scope("gateway:invoke")),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    orchestrator: AIGatewayOrchestrator = Depends(get_gateway_orchestrator),  # noqa: B008
) -> ChatCompletionResponse:
    """Inspect, sanitize, forward to configured LLM provider, and scan response."""
    raw_messages = [m.model_dump(exclude_none=True) for m in payload.messages]
    result = await orchestrator.process_chat_completion(
        db,
        tenant_id=tenant.tenant_id,
        session_id=payload.session_id,
        external_user_ref=payload.user_id,
        raw_messages=raw_messages,
        provider_name=payload.provider,
        model=payload.model,
        temperature=payload.temperature,
        max_tokens=payload.max_tokens,
        language=payload.language,
        policy_id=payload.policy_id,
        data_classification=payload.data_classification,
        operation=payload.operation,
    )
    return ChatCompletionResponse(
        request_id=result.request_id,
        session_id=uuid.UUID(result.session_id),
        provider=result.provider,
        model=result.model,
        message=ChatMessageResponse(
            role=result.message.role,
            content=result.message.content,
            tool_calls=[
                ChatToolCall(
                    id=tc.id,
                    type=tc.type,
                    function=ChatToolFunction(
                        name=tc.function.name,
                        arguments=tc.function.arguments,
                    ),
                )
                for tc in result.message.tool_calls
            ],
        ),
        finish_reason=result.finish_reason,
        usage=result.usage,
        privacy_metadata=PrivacyMetadata(
            outcome=result.outcome,
            policy_id=uuid.UUID(result.policy_id) if result.policy_id else None,
            policy_version=result.policy_version,
            provider_config_version=result.provider_config_version,
            entities_detected=result.entities_detected,
            entity_types=result.entity_types,
            actions_summary=result.actions_summary,
            response_scan_outcome=result.response_scan_outcome,
            degraded=result.degraded,
            latency_ms=result.latency_ms,
        ),
    )
