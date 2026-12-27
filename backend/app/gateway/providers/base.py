"""LLM provider adapter interface and normalized error types."""

from __future__ import annotations

from typing import Protocol

from app.gateway.types import ProviderRequest, ProviderResponse


class ProviderError(Exception):
    """Base normalized provider error with safe category (no raw body)."""

    def __init__(self, category: str, message: str, *, status_code: int = 502) -> None:
        super().__init__(message)
        self.category = category
        self.message = message
        self.status_code = status_code


class ProviderAuthError(ProviderError):
    def __init__(self) -> None:
        super().__init__(
            category="provider_auth_error",
            message="LLM provider authentication failed.",
            status_code=502,
        )


class ProviderRateLimitError(ProviderError):
    def __init__(self) -> None:
        super().__init__(
            category="provider_rate_limited",
            message="LLM provider rate limit exceeded.",
            status_code=429,
        )


class ProviderTimeoutError(ProviderError):
    def __init__(self) -> None:
        super().__init__(
            category="provider_timeout",
            message="LLM provider request timed out.",
            status_code=504,
        )


class ProviderServerError(ProviderError):
    def __init__(self) -> None:
        super().__init__(
            category="provider_server_error",
            message="LLM provider returned an error.",
            status_code=502,
        )


class ProviderMalformedResponseError(ProviderError):
    def __init__(self) -> None:
        super().__init__(
            category="provider_malformed_response",
            message="LLM provider returned an unexpected response format.",
            status_code=502,
        )


class LLMProviderAdapter(Protocol):
    """Provider-agnostic interface accepting ONLY already-sanitized requests."""

    name: str

    async def complete(self, request: ProviderRequest) -> ProviderResponse:
        """Send a sanitized request to the provider and return a normalized response."""
        ...
