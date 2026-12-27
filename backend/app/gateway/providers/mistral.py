"""Async HTTPX provider adapter for Mistral AI (Phase 4).

Never logs request bodies, prompts, API keys, or raw completions.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from app.gateway.normalizer import role_cast
from app.gateway.providers.base import (
    ProviderAuthError,
    ProviderError,
    ProviderMalformedResponseError,
    ProviderRateLimitError,
    ProviderServerError,
    ProviderTimeoutError,
)
from app.gateway.types import (
    NormalizedMessage,
    NormalizedToolCall,
    NormalizedToolFunction,
    ProviderRequest,
    ProviderResponse,
)

logger = logging.getLogger(__name__)


class MistralProviderAdapter:
    """Direct async HTTPX adapter for Mistral's /v1/chat/completions API."""

    name = "mistral"

    def __init__(
        self,
        *,
        api_key: str | None,
        base_url: str = "https://api.mistral.ai",
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._max_retries = max(0, max_retries)
        self._transport = transport

    def _serialize_message(self, msg: NormalizedMessage) -> dict[str, Any]:
        payload: dict[str, Any] = {"role": msg.role, "content": msg.content}
        if msg.name is not None:
            payload["name"] = msg.name
        if msg.tool_call_id is not None:
            payload["tool_call_id"] = msg.tool_call_id
        if msg.tool_calls:
            payload["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": tc.type,
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in msg.tool_calls
            ]
        return payload

    def _parse_response(self, data: dict[str, Any], requested_model: str) -> ProviderResponse:
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ProviderMalformedResponseError()
        first = choices[0]
        if not isinstance(first, dict):
            raise ProviderMalformedResponseError()
        msg_raw = first.get("message")
        if not isinstance(msg_raw, dict):
            raise ProviderMalformedResponseError()

        content_val = msg_raw.get("content")
        content_str = content_val if isinstance(content_val, str) else ""

        parsed_tool_calls: list[NormalizedToolCall] = []
        raw_tcs = msg_raw.get("tool_calls") or []
        if isinstance(raw_tcs, list):
            for tc in raw_tcs:
                if not isinstance(tc, dict):
                    continue
                func = tc.get("function")
                if not isinstance(func, dict) or not isinstance(func.get("name"), str):
                    continue
                args = func.get("arguments", "")
                parsed_tool_calls.append(
                    NormalizedToolCall(
                        id=str(tc.get("id", "")),
                        type=str(tc.get("type", "function")),
                        function=NormalizedToolFunction(
                            name=func["name"],
                            arguments=args if isinstance(args, str) else "",
                        ),
                    )
                )

        usage_raw = data.get("usage")
        usage: dict[str, int] = {}
        if isinstance(usage_raw, dict):
            for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
                if isinstance(usage_raw.get(k), int):
                    usage[k] = usage_raw[k]

        return ProviderResponse(
            provider=self.name,
            model=str(data.get("model") or requested_model),
            message=NormalizedMessage(
                role=role_cast(str(msg_raw.get("role", "assistant"))),
                content=content_str,
                tool_calls=parsed_tool_calls,
            ),
            finish_reason=(
                str(first["finish_reason"]) if first.get("finish_reason") is not None else None
            ),
            usage=usage,
        )

    async def complete(self, request: ProviderRequest) -> ProviderResponse:
        if not self._api_key:
            raise ProviderError(
                category="provider_not_configured",
                message="Mistral API key is not configured.",
                status_code=503,
            )

        body: dict[str, Any] = {
            "model": request.model,
            "messages": [self._serialize_message(m) for m in request.messages],
        }
        if request.temperature is not None:
            body["temperature"] = request.temperature
        if request.max_tokens is not None:
            body["max_tokens"] = request.max_tokens

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        url = f"{self._base_url}/v1/chat/completions"

        last_error: ProviderError | None = None
        async with httpx.AsyncClient(
            timeout=self._timeout_seconds,
            transport=self._transport,
        ) as client:
            for attempt in range(self._max_retries + 1):
                try:
                    resp = await client.post(url, json=body, headers=headers)
                except httpx.TimeoutException:
                    last_error = ProviderTimeoutError()
                except httpx.HTTPError:
                    last_error = ProviderServerError()
                else:
                    if resp.status_code == 200:
                        try:
                            data = resp.json()
                        except ValueError as exc:
                            raise ProviderMalformedResponseError() from exc
                        if not isinstance(data, dict):
                            raise ProviderMalformedResponseError()
                        return self._parse_response(data, request.model)

                    if resp.status_code in (401, 403):
                        raise ProviderAuthError()
                    if resp.status_code == 429:
                        last_error = ProviderRateLimitError()
                    elif resp.status_code >= 500:
                        last_error = ProviderServerError()
                    else:
                        raise ProviderServerError()

                if attempt < self._max_retries:
                    backoff = 0.25 * (2**attempt)
                    logger.warning(
                        "Transient Mistral error; retrying",
                        extra={
                            "extra_fields": {
                                "attempt": attempt + 1,
                                "error_category": last_error.category,
                                "backoff_seconds": backoff,
                            }
                        },
                    )
                    await asyncio.sleep(backoff)

        assert last_error is not None
        raise last_error
