"""FastAPI application factory and entrypoint for Phase 1 Foundation."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.audit import router as audit_router
from app.api.chat import router as chat_router
from app.api.detection import router as detection_router
from app.api.erasure import router as erasure_router
from app.api.health import router as health_router
from app.api.metrics import router as metrics_router
from app.api.policies import router as policies_router
from app.api.providers import router as providers_router
from app.api.rag import router as rag_router
from app.api.sessions import router as sessions_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.db.redis import RedisManager
from app.db.session import DatabaseManager
from app.detection.engine import DetectionEngine
from app.erasure.adapters.postgres_adapter import PostgresErasureAdapter
from app.erasure.adapters.redis_adapter import RedisErasureAdapter
from app.erasure.adapters.vault_adapter import TokenVaultErasureAdapter
from app.erasure.orchestrator import ErasureOrchestrator
from app.gateway.orchestrator import AIGatewayOrchestrator
from app.gateway.providers.base import LLMProviderAdapter
from app.gateway.providers.mistral import MistralProviderAdapter
from app.rag.embeddings import LocalHashEmbeddingProvider
from app.rag.service import RagService
from app.rag.vector_store import InMemoryVectorStore, QdrantVectorStore, VectorStore
from app.session.manager import SessionPrivacyManager
from app.vault.key_manager import KeyManager

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    *,
    db_manager: DatabaseManager | None = None,
    redis_manager: RedisManager | None = None,
    detection_engine: DetectionEngine | None = None,
    key_manager: KeyManager | None = None,
    provider_adapter: LLMProviderAdapter | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.log_level)

    db = db_manager or DatabaseManager(resolved_settings.database_url)
    redis = redis_manager or RedisManager(
        resolved_settings.redis_url,
        namespace=resolved_settings.redis_namespace,
    )
    detector = detection_engine or DetectionEngine(
        enable_nlp=resolved_settings.enable_nlp_detection,
        spacy_model_name=resolved_settings.spacy_model_name,
    )
    keys = key_manager or KeyManager(
        active_encryption_version=resolved_settings.vault_encryption_key_version,
        active_encryption_key_b64=resolved_settings.vault_encryption_key,
        previous_encryption_keys_json=resolved_settings.vault_previous_keys_json,
        active_hmac_version=resolved_settings.hmac_key_version,
        active_hmac_key=resolved_settings.hmac_secret_key,
        previous_hmac_keys_json=resolved_settings.hmac_previous_keys_json,
    )
    privacy_manager = SessionPrivacyManager(key_manager=keys, detection_engine=detector)
    provider = provider_adapter or MistralProviderAdapter(
        api_key=resolved_settings.mistral_api_key,
        base_url=resolved_settings.mistral_base_url,
        timeout_seconds=resolved_settings.llm_timeout_seconds,
        max_retries=resolved_settings.llm_max_retries,
    )
    orchestrator = AIGatewayOrchestrator(
        session_privacy_manager=privacy_manager,
        provider_adapter=provider,
        default_provider=resolved_settings.default_llm_provider,
        default_model=resolved_settings.default_llm_model,
        max_messages=resolved_settings.max_chat_messages,
        max_total_chars=resolved_settings.max_detect_text_chars,
        response_pii_action=resolved_settings.response_pii_action,
    )
    erasure_orchestrator = ErasureOrchestrator(
        adapters=[
            TokenVaultErasureAdapter(),
            RedisErasureAdapter(redis),
            PostgresErasureAdapter(),
        ]
    )
    vector_store: VectorStore = (
        QdrantVectorStore(
            url=resolved_settings.qdrant_url,
            api_key=resolved_settings.qdrant_api_key,
        )
        if resolved_settings.qdrant_url
        else InMemoryVectorStore()
    )
    rag_service = RagService(
        detection_engine=detector,
        key_manager=keys,
        embedding_provider=LocalHashEmbeddingProvider(
            dimension=resolved_settings.embedding_dimension
        ),
        vector_store=vector_store,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        db.init()
        redis.init()
        if detector.nlp_status == "uninitialized":
            detector.load_models()
        logger.info(
            "Application started",
            extra={
                "extra_fields": {
                    "env": resolved_settings.app_env,
                    "nlp_status": detector.nlp_status,
                    "vault_configured": keys.is_configured,
                    "llm_provider": resolved_settings.default_llm_provider,
                }
            },
        )
        try:
            yield
        finally:
            await redis.close()
            await db.dispose()
            logger.info("Application shutdown completed")

    app = FastAPI(
        title="DPDP Shield API",
        version="0.7.0",
        docs_url="/docs" if resolved_settings.app_env != "production" else None,
        redoc_url="/redoc" if resolved_settings.app_env != "production" else None,
        lifespan=lifespan,
    )

    app.state.settings = resolved_settings
    app.state.db = db
    app.state.redis = redis
    app.state.detection_engine = detector
    app.state.key_manager = keys
    app.state.session_privacy_manager = privacy_manager
    app.state.gateway_orchestrator = orchestrator
    app.state.erasure_orchestrator = erasure_orchestrator
    app.state.rag_service = rag_service

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )
    app.add_middleware(
        RequestContextMiddleware,
        max_body_bytes=resolved_settings.max_request_body_bytes,
    )

    register_exception_handlers(app)

    v1_router = APIRouter(prefix="/v1")
    v1_router.include_router(health_router)
    v1_router.include_router(sessions_router)
    v1_router.include_router(detection_router)
    v1_router.include_router(chat_router)
    v1_router.include_router(policies_router)
    v1_router.include_router(audit_router)
    v1_router.include_router(providers_router)
    v1_router.include_router(erasure_router)
    v1_router.include_router(rag_router)
    v1_router.include_router(metrics_router)
    app.include_router(v1_router)

    return app


app = create_app()
