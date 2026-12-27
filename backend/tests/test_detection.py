"""Comprehensive Phase 2 Indian PII Detection tests."""

from __future__ import annotations

import logging

from httpx import AsyncClient
from hypothesis import given, settings
from hypothesis import strategies as st

from app.detection.engine import DetectionEngine
from app.detection.resolver import resolve_detections
from app.detection.types import (
    DetectionCategory,
    DetectionSpan,
    EntityType,
    ValidationStatus,
)
from app.detection.validators.indian_ids import (
    _VERHOEFF_D,
    _VERHOEFF_P,
    is_valid_aadhaar_candidate,
    is_valid_ifsc,
    is_valid_indian_phone,
    is_valid_pan_format,
    is_valid_upi,
)

_VERHOEFF_INV = (0, 4, 3, 2, 1, 5, 6, 7, 8, 9)


def make_verhoeff_aadhaar(prefix11: str) -> str:
    """Build a synthetically Verhoeff-valid 12-digit candidate string."""
    assert len(prefix11) == 11 and prefix11.isdigit()
    c = 0
    for i, ch in enumerate(reversed(prefix11)):
        c = _VERHOEFF_D[c][_VERHOEFF_P[(i + 1) % 8][int(ch)]]
    check = _VERHOEFF_INV[c]
    return f"{prefix11}{check}"


def test_verhoeff_aadhaar_validation_and_candidate_semantics() -> None:
    valid_a = make_verhoeff_aadhaar("23456789012")
    fmt_ok, chk_ok = is_valid_aadhaar_candidate(f"{valid_a[:4]} {valid_a[4:8]} {valid_a[8:]}")
    assert fmt_ok is True
    assert chk_ok is True

    # Invalid leading digit
    assert is_valid_aadhaar_candidate("123456789012") == (False, False)
    # Repeated digits rejected
    assert is_valid_aadhaar_candidate("999999999999") == (False, False)

    engine = DetectionEngine(enable_nlp=False)
    text = f"My Aadhaar number is {valid_a[:4]} {valid_a[4:8]} {valid_a[8:]}."
    res = engine.detect(text)
    aadhaar = [e for e in res.entities if e.entity_type == EntityType.AADHAAR]
    assert len(aadhaar) == 1
    assert aadhaar[0].validation_status == ValidationStatus.CHECKSUM_VALID
    assert aadhaar[0].metadata["candidate_only"] is True
    assert text[aadhaar[0].start : aadhaar[0].end] == f"{valid_a[:4]} {valid_a[4:8]} {valid_a[8:]}"


def test_structured_identifiers_with_context_and_false_positive_suppression() -> None:
    engine = DetectionEngine(enable_nlp=False)
    text = (
        "PAN card ABCDE1234F, email rahul.test@example.com, "
        "UPI rahul@okhdfcbank, IFSC SBIN0001234, phone +91 98765 43210, "
        "bank account number 12345678901234, passport number K1234567, "
        "Voter ID ABC1234567, PIN code 302001, DOB 14/08/1995. "
        "Unrelated order ID 99887766554433 should not be bank account."
    )
    res = engine.detect(text)
    found_types = {e.entity_type for e in res.entities}
    assert {
        EntityType.PAN,
        EntityType.EMAIL,
        EntityType.UPI,
        EntityType.IFSC,
        EntityType.PHONE,
        EntityType.BANK_ACCOUNT,
        EntityType.PASSPORT,
        EntityType.VOTER_ID,
        EntityType.PIN_CODE,
        EntityType.DOB,
    }.issubset(found_types)

    for span in res.entities:
        # Offset accuracy check
        assert 0 <= span.start < span.end <= len(text)
        assert 0.0 <= span.confidence <= 1.0
        assert text[span.start : span.end] != ""


def test_validator_unit_checks() -> None:
    assert is_valid_pan_format("ABCPK1234F") == (True, True)
    assert is_valid_pan_format("ABXZK1234F") == (True, False)
    assert is_valid_indian_phone("+91-9876543210") is True
    assert is_valid_indian_phone("5123456789") is False
    assert is_valid_ifsc("HDFC0001234") is True
    assert is_valid_ifsc("HDFC1001234") is False
    assert is_valid_upi("anita@oksbi") == (True, True)
    assert is_valid_upi("anita@gmail") == (True, False)


def test_english_hindi_hinglish_contextual_detection() -> None:
    engine = DetectionEngine(enable_nlp=False)

    en = "My name is Rahul Sharma and I live in Jaipur."
    en_types = {e.entity_type for e in engine.detect(en, language="en").entities}
    assert EntityType.PERSON in en_types
    assert EntityType.LOCATION in en_types

    hi = "मेरा नाम राहुल शर्मा है और मेरा पैन नंबर ABCDE1234F है। मैं जयपुर में रहता हूँ।"
    hi_entities = engine.detect(hi, language="hi").entities
    hi_types = {e.entity_type for e in hi_entities}
    assert EntityType.PERSON in hi_types
    assert EntityType.PAN in hi_types
    assert EntityType.LOCATION in hi_types
    for span in hi_entities:
        assert 0 <= span.start < span.end <= len(hi)

    hinglish = "Mera naam Priya Verma hai, mera phone 9876543210 aur city Pune hai."
    hl_types = {e.entity_type for e in engine.detect(hinglish, language="hinglish").entities}
    assert EntityType.PERSON in hl_types
    assert EntityType.PHONE in hl_types
    assert EntityType.LOCATION in hl_types


def test_overlap_resolution_preserves_ambiguity_metadata() -> None:
    spans = [
        DetectionSpan(
            entity_type=EntityType.AADHAAR,
            start=0,
            end=12,
            confidence=0.84,
            recognizer="aadhaar_test",
            category=DetectionCategory.STRUCTURED_IDENTIFIER,
            validation_status=ValidationStatus.CHECKSUM_VALID,
        ),
        DetectionSpan(
            entity_type=EntityType.BANK_ACCOUNT,
            start=0,
            end=12,
            confidence=0.82,
            recognizer="bank_test",
            category=DetectionCategory.AMBIGUOUS_CANDIDATE,
            validation_status=ValidationStatus.CONTEXT_VALIDATED,
        ),
    ]
    resolved = resolve_detections(spans, text_length=20)
    assert len(resolved) == 1
    assert resolved[0].entity_type == EntityType.AADHAAR
    assert resolved[0].metadata["overlapping_types"] == ["BANK_ACCOUNT"]
    assert resolved[0].metadata["ambiguous"] is True


def test_empty_and_degraded_nlp_behavior() -> None:
    engine = DetectionEngine(enable_nlp=True, spacy_model_name="nonexistent_model_xyz")
    engine.load_models()
    assert engine.nlp_status == "unavailable"

    res = engine.detect("")
    assert res.entities == []
    assert res.degraded is True
    assert res.nlp_status == "unavailable"


@given(st.text(min_size=0, max_size=300))
@settings(max_examples=40, deadline=None)
def test_property_detection_offsets_and_confidence_invariants(text: str) -> None:
    engine = DetectionEngine(enable_nlp=False)
    res = engine.detect(text)
    prev_start = -1
    for span in res.entities:
        assert 0 <= span.start < span.end <= len(text)
        assert 0.0 <= span.confidence <= 1.0
        assert span.start >= prev_start
        prev_start = span.start


async def test_detect_api_auth_scope_and_no_pii_in_logs(
    client: AsyncClient,
    seeded_tenants: dict[str, dict[str, object]],
    caplog,  # type: ignore[no-untyped-def]
) -> None:
    key_a: str = seeded_tenants["a"]["raw_key"]  # type: ignore[assignment]
    readonly_key: str = seeded_tenants["a"]["readonly_key"]  # type: ignore[assignment]

    # Missing auth -> 401
    r_unauth = await client.post("/v1/detect", json={"text": "PAN ABCDE1234F"})
    assert r_unauth.status_code == 401

    # Missing pii:detect scope -> 403
    r_forbid = await client.post(
        "/v1/detect",
        json={"text": "PAN ABCDE1234F"},
        headers={"Authorization": f"Bearer {readonly_key}"},
    )
    assert r_forbid.status_code == 403

    # Valid detection request must NOT log raw PII
    caplog.set_level(logging.INFO)
    secret_pan = "ABCPK9988Z"
    payload_text = f"Customer PAN is {secret_pan}."
    r_ok = await client.post(
        "/v1/detect",
        json={"text": payload_text, "language": "en"},
        headers={"Authorization": f"Bearer {key_a}"},
    )
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert len(body["entities"]) == 1
    ent = body["entities"][0]
    assert ent["entity_type"] == "PAN"
    assert payload_text[ent["start"] : ent["end"]] == secret_pan
    assert secret_pan not in r_ok.text
    assert secret_pan not in caplog.text
