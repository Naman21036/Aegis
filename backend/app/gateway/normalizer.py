"""Conversation normalization and safe validation for incoming chat payloads."""

from __future__ import annotations

import json
from typing import Any

from app.core.exceptions import AppError
from app.gateway.types import (
    MessageRole,
    NormalizedMessage,
    NormalizedToolCall,
    NormalizedToolFunction,
)

_ALLOWED_ROLES: frozenset[str] = frozenset({"system", "user", "assistant", "tool"})


def _extract_content_text(content: Any) -> str:
    """Extract inspectable text from string or supported structured content."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text" and isinstance(
                item.get("text"), str
            ):
                parts.append(item["text"])
            else:
                raise AppError(
                    code="unsupported_content_type",
                    message="Only text and text-part structured content are supported.",
                    status_code=422,
                )
        return "\n".join(parts)
    if isinstance(content, dict):
        return json.dumps(content, ensure_ascii=False)
    raise AppError(
        code="invalid_message_content",
        message="Unsupported message content structure.",
        status_code=422,
    )


def normalize_messages(
    raw_messages: list[dict[str, Any]],
    *,
    max_messages: int,
    max_total_chars: int,
) -> list[NormalizedMessage]:
    """Normalize and bound all conversation messages prior to inspection."""
    if not raw_messages:
        raise AppError(
            code="empty_messages",
            message="At least one conversation message is required.",
            status_code=422,
        )
    if len(raw_messages) > max_messages:
        raise AppError(
            code="too_many_messages",
            message="Conversation exceeds maximum allowed message count.",
            status_code=422,
        )

    normalized: list[NormalizedMessage] = []
    total_chars = 0

    for msg in raw_messages:
        role = msg.get("role")
        if role not in _ALLOWED_ROLES:
            raise AppError(
                code="invalid_role",
                message="Unsupported message role.",
                status_code=422,
            )

        content_text = _extract_content_text(msg.get("content"))
        total_chars += len(content_text)

        tool_calls: list[NormalizedToolCall] = []
        raw_tcs = msg.get("tool_calls") or []
        if not isinstance(raw_tcs, list):
            raise AppError(
                code="invalid_tool_calls",
                message="tool_calls must be a list.",
                status_code=422,
            )
        for tc in raw_tcs:
            if not isinstance(tc, dict):
                raise AppError(
                    code="invalid_tool_call",
                    message="Each tool call must be an object.",
                    status_code=422,
                )
            func = tc.get("function")
            if not isinstance(func, dict) or not isinstance(func.get("name"), str):
                raise AppError(
                    code="invalid_tool_call",
                    message="Tool call function must include a valid name.",
                    status_code=422,
                )
            raw_args = func.get("arguments", "")
            args_str = (
                raw_args
                if isinstance(raw_args, str)
                else json.dumps(raw_args, ensure_ascii=False)
            )
            total_chars += len(args_str)
            tool_calls.append(
                NormalizedToolCall(
                    id=str(tc.get("id", "")),
                    type=str(tc.get("type", "function")),
                    function=NormalizedToolFunction(name=func["name"], arguments=args_str),
                )
            )

        if total_chars > max_total_chars:
            raise AppError(
                code="conversation_too_large",
                message="Total conversation text exceeds maximum allowed length.",
                status_code=413,
            )

        normalized.append(
            NormalizedMessage(
                role=role,  # type: ignore[arg-type]
                content=content_text,
                name=str(msg["name"]) if msg.get("name") is not None else None,
                tool_call_id=(
                    str(msg["tool_call_id"]) if msg.get("tool_call_id") is not None else None
                ),
                tool_calls=tool_calls,
            )
        )

    return normalized


def role_cast(role: str) -> MessageRole:
    if role in _ALLOWED_ROLES:
        return role  # type: ignore[return-value]
    return "assistant"
