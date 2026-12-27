"""Celery background worker configuration for durable distributed erasure tasks."""

from __future__ import annotations

import asyncio
import os
import uuid

from celery import Celery

from app.core.config import get_settings
from app.db.redis import RedisManager
from app.db.session import DatabaseManager
from app.erasure.adapters.postgres_adapter import PostgresErasureAdapter
from app.erasure.adapters.redis_adapter import RedisErasureAdapter
from app.erasure.adapters.vault_adapter import TokenVaultErasureAdapter
from app.erasure.orchestrator import ErasureOrchestrator

BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/1")
RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/2")

celery_app = Celery(
    "dpdp_shield_erasure",
    broker=BROKER_URL,
    backend=RESULT_BACKEND,
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_time_limit=300,
    worker_prefetch_multiplier=1,
)


async def _run_erasure_async(tenant_id_str: str, request_id_str: str) -> str:
    settings = get_settings()
    db = DatabaseManager(settings.database_url)
    redis = RedisManager(settings.redis_url, namespace=settings.redis_namespace)
    db.init()
    redis.init()
    try:
        orchestrator = ErasureOrchestrator(
            adapters=[
                TokenVaultErasureAdapter(),
                RedisErasureAdapter(redis),
                PostgresErasureAdapter(),
            ]
        )
        async with db.session_factory() as session:
            req = await orchestrator.execute_request(
                session,
                tenant_id=uuid.UUID(tenant_id_str),
                request_id=uuid.UUID(request_id_str),
                actor="celery_worker",
            )
            return req.status
    finally:
        await redis.close()
        await db.dispose()


@celery_app.task(
    name="dpdp.erasure.execute_request",
    bind=True,
    max_retries=3,
    default_retry_delay=5,
)
def execute_erasure_request_task(self, tenant_id: str, request_id: str) -> str:  # type: ignore[no-untyped-def]
    """Idempotent Celery task executing erasure; PostgreSQL holds authoritative state."""
    try:
        return asyncio.run(_run_erasure_async(tenant_id, request_id))
    except Exception as exc:
        raise self.retry(exc=exc, countdown=2**self.request.retries) from exc
