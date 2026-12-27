"""Phase 5 tests: provider governance, live verification, and multimodal security."""

from __future__ import annotations

import io
import os

import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image

from app.core.config import Settings
from app.core.exceptions import AppError
from app.db.session import DatabaseManager
from app.detection.engine import DetectionEngine
from app.gateway.providers.base import (
    ProviderAuthError,
    ProviderRateLimitError,
)
from app.gateway.providers.mistral import MistralProviderAdapter
from app.main import create_app
from app.models.policy import PolicyAction
from app.multimodal.image_inspector import ImagePrivacyInspector
from app.multimodal.url_safety import validate_safe_remote_url
from app.privacy.policy_engine import PolicyEvaluationContext, PolicySnapshot
from app.services.provider_governance import verify_provider_live
from tests.conftest import FakeRedisManager
from tests.test_gateway import RecordingProviderAdapter


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


async def test_provider_governance_blocks_disabled_unapproved_and_classification(
    test_settings: Settings,
    db_manager: DatabaseManager,
    fake_redis: FakeRedisManager,
    seeded_tenants: dict[str, dict[str, object]],
) -> None:
    key_a: str = seeded_tenants["a"]["raw_key"]  # type: ignore[assignment]
    headers = {"Authorization": f"Bearer {key_a}"}
    provider = RecordingProviderAdapter()
    app = create_app(
        settings=test_settings,
        db_manager=db_manager,
        redis_manager=fake_redis,
        provider_adapter=provider,
    )

    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac,
    ):
        gov = (await ac.get("/v1/providers/mistral/governance", headers=headers)).json()
        assert gov["retention_status"] == "unknown"
        assert "cannot guarantee deletion" in gov["external_warning"].lower()
        assert gov["config_version"] == 1

        sess = (
            await ac.post("/v1/sessions", json={"user_id": "u-gov"}, headers=headers)
        ).json()["session_id"]

        # Disable provider -> gateway blocks call
        upd = await ac.patch(
            "/v1/providers/mistral/governance",
            json={"enabled": False},
            headers=headers,
        )
        assert upd.status_code == 200
        assert upd.json()["config_version"] == 2

        blocked = await ac.post(
            "/v1/chat/completions",
            json={
                "session_id": sess,
                "user_id": "u-gov",
                "messages": [{"role": "user", "content": "hi"}],
            },
            headers=headers,
        )
        assert blocked.status_code == 403
        assert len(provider.requests) == 0

        # Re-enable but restrict classification -> 'restricted' blocked
        await ac.patch(
            "/v1/providers/mistral/governance",
            json={"enabled": True, "supported_classifications": ["public", "internal"]},
            headers=headers,
        )
        blocked_class = await ac.post(
            "/v1/chat/completions",
            json={
                "session_id": sess,
                "user_id": "u-gov",
                "data_classification": "restricted",
                "messages": [{"role": "user", "content": "hi"}],
            },
            headers=headers,
        )
        assert blocked_class.status_code == 403
        assert len(provider.requests) == 0


async def test_provider_verification_error_classification_mocked(
    db_session,  # type: ignore[no-untyped-def]
    seeded_tenants: dict[str, dict[str, object]],
) -> None:
    import uuid

    org_id: uuid.UUID = seeded_tenants["a"]["org"].id  # type: ignore[attr-defined]

    class AuthFailAdapter:
        name = "mistral"

        async def complete(self, request):  # type: ignore[no-untyped-def]
            raise ProviderAuthError()

    rec_auth = await verify_provider_live(
        db_session,
        tenant_id=org_id,
        provider_adapter=AuthFailAdapter(),
        model="mistral-small-latest",
        verified_by="test",
    )
    assert rec_auth.status == "auth_error"

    class RateFailAdapter:
        name = "mistral"

        async def complete(self, request):  # type: ignore[no-untyped-def]
            raise ProviderRateLimitError()

    rec_rl = await verify_provider_live(
        db_session,
        tenant_id=org_id,
        provider_adapter=RateFailAdapter(),
        model="mistral-small-latest",
        verified_by="test",
    )
    assert rec_rl.status == "rate_limited"

    rec_missing = await verify_provider_live(
        db_session,
        tenant_id=org_id,
        provider_adapter=MistralProviderAdapter(api_key=None),
        model="mistral-small-latest",
        verified_by="test",
    )
    assert rec_missing.status == "not_configured"


@pytest.mark.skipif(
    os.getenv("RUN_LIVE_MISTRAL_TESTS") != "1" or not os.getenv("MISTRAL_API_KEY"),
    reason="Opt-in live Mistral verification requires RUN_LIVE_MISTRAL_TESTS=1 and MISTRAL_API_KEY",
)
async def test_live_mistral_provider_opt_in(
    db_session,  # type: ignore[no-untyped-def]
    seeded_tenants: dict[str, dict[str, object]],
) -> None:
    import uuid

    org_id: uuid.UUID = seeded_tenants["a"]["org"].id  # type: ignore[attr-defined]
    adapter = MistralProviderAdapter(api_key=os.getenv("MISTRAL_API_KEY"))
    rec = await verify_provider_live(
        db_session,
        tenant_id=org_id,
        provider_adapter=adapter,
        model=os.getenv("DEFAULT_LLM_MODEL", "mistral-small-latest"),
        verified_by="opt-in-live-test",
    )
    assert rec.status == "ok"


def test_multimodal_image_validation_ocr_and_ssrf() -> None:
    import uuid

    engine = DetectionEngine(enable_nlp=False)
    policy = PolicySnapshot(
        policy_id=uuid.uuid4(),
        version=1,
        name="img-policy",
        default_action=PolicyAction.TOKENIZE,
        rules=[{"entity_type": "PAN", "action": "BLOCK", "priority": 100}],
    )
    ctx = PolicyEvaluationContext(tenant_id=uuid.uuid4())
    png = _make_png_bytes()

    # 1. No OCR -> fail closed
    res_no_ocr = ImagePrivacyInspector(detection_engine=engine, ocr_engine=None).inspect_bytes(
        png, declared_mime="image/png", policy=policy, context=ctx
    )
    assert res_no_ocr.safe is False
    assert res_no_ocr.reason == "ocr_inspection_unavailable"

    # 2. MIME mismatch rejected
    res_mime = ImagePrivacyInspector(detection_engine=engine, ocr_engine=None).inspect_bytes(
        png, declared_mime="image/jpeg", policy=policy, context=ctx
    )
    assert res_mime.safe is False
    assert res_mime.reason == "mime_type_mismatch"

    # 3. Invalid image bytes rejected
    res_bad = ImagePrivacyInspector(detection_engine=engine, ocr_engine=None).inspect_bytes(
        b"not-an-image", declared_mime="image/png", policy=policy, context=ctx
    )
    assert res_bad.safe is False
    assert res_bad.reason == "invalid_image_format"

    # 4. Oversized image rejected
    res_big = ImagePrivacyInspector(
        detection_engine=engine, ocr_engine=None, max_bytes=10
    ).inspect_bytes(png, policy=policy, context=ctx)
    assert res_big.safe is False
    assert res_big.reason == "media_too_large"

    # 5. OCR extracting PII -> blocked
    class MockPiiOcr:
        name = "mock_ocr"

        def extract_text(self, image_bytes: bytes) -> str:
            return "Synthetic PAN card ABCPK1234F"

    res_pii = ImagePrivacyInspector(
        detection_engine=engine, ocr_engine=MockPiiOcr()
    ).inspect_bytes(png, declared_mime="image/png", policy=policy, context=ctx)
    assert res_pii.safe is False
    assert res_pii.reason == "image_contains_protected_pii"
    assert "PAN" in res_pii.extracted_entity_types

    # 6. OCR clean text -> allowed
    class MockCleanOcr:
        name = "mock_ocr"

        def extract_text(self, image_bytes: bytes) -> str:
            return "Quarterly architecture diagram overview."

    res_ok = ImagePrivacyInspector(
        detection_engine=engine, ocr_engine=MockCleanOcr()
    ).inspect_bytes(png, declared_mime="image/png", policy=policy, context=ctx)
    assert res_ok.safe is True
    assert res_ok.decision == "allow"

    # 7. SSRF protection blocks private, loopback, link-local, and non-HTTP schemes
    for bad_url in (
        "file:///etc/passwd",
        "http://127.0.0.1/secret.png",
        "http://localhost/secret.png",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/internal.png",
    ):
        with pytest.raises(AppError):
            validate_safe_remote_url(bad_url)
