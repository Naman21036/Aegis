"""HTTP middleware for correlation IDs, request size limits, and safe logging."""

from __future__ import annotations

import logging
import time
import uuid

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from app.core.logging import correlation_id_ctx

logger = logging.getLogger(__name__)

CORRELATION_HEADER = "X-Request-ID"


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Attach correlation ID, enforce body size limits, and emit safe request logs."""

    def __init__(self, app: FastAPI, max_body_bytes: int) -> None:
        super().__init__(app)
        self.max_body_bytes = max_body_bytes

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        incoming_id = request.headers.get(CORRELATION_HEADER)
        request_id = incoming_id.strip() if incoming_id and len(incoming_id) <= 128 else str(
            uuid.uuid4()
        )
        token = correlation_id_ctx.set(request_id)
        start = time.perf_counter()

        try:
            content_length = request.headers.get("content-length")
            if content_length is not None:
                try:
                    length_val = int(content_length)
                except ValueError:
                    return JSONResponse(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        content={
                            "error": {
                                "code": "invalid_content_length",
                                "message": "Invalid Content-Length header.",
                                "request_id": request_id,
                            }
                        },
                    )
                if length_val > self.max_body_bytes:
                    return JSONResponse(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        content={
                            "error": {
                                "code": "payload_too_large",
                                "message": "Request payload exceeds allowed size limit.",
                                "request_id": request_id,
                            }
                        },
                    )

            response = await call_next(request)
            response.headers[CORRELATION_HEADER] = request_id
            response.headers.setdefault("X-Content-Type-Options", "nosniff")
            response.headers.setdefault("X-Frame-Options", "DENY")
            response.headers.setdefault("Referrer-Policy", "no-referrer")

            elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
            logger.info(
                "HTTP request completed",
                extra={
                    "extra_fields": {
                        "method": request.method,
                        "path": request.url.path,
                        "status_code": response.status_code,
                        "latency_ms": elapsed_ms,
                    }
                },
            )
            return response
        finally:
            correlation_id_ctx.reset(token)
