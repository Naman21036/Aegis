"""Async Redis client manager with namespacing and safe health checks."""

from __future__ import annotations

import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


class RedisManager:
    """Manages async Redis connection lifecycle.

    Redis is used strictly for ephemeral cache/state, never as the authoritative
    store for persistent session ownership or security decisions.
    """

    def __init__(self, redis_url: str, namespace: str = "dpdp_shield") -> None:
        self.redis_url = redis_url
        self.namespace = namespace
        self._client: Redis | None = None

    @property
    def client(self) -> Redis:
        if self._client is None:
            raise RuntimeError("Redis client is not initialized.")
        return self._client

    def key(self, *parts: str) -> str:
        """Build a namespaced Redis key."""
        return ":".join((self.namespace, *parts))

    def init(self) -> None:
        if self._client is not None:
            return
        self._client = Redis.from_url(
            self.redis_url,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def check_health(self) -> bool:
        if self._client is None:
            return False
        try:
            return bool(await self._client.ping())
        except (RedisError, OSError) as exc:
            logger.warning(
                "Redis health check failed",
                extra={"extra_fields": {"error_type": type(exc).__name__}},
            )
            return False
