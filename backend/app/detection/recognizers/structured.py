"""Deterministic structured Indian identifier recognizers.

Every recognizer preserves exact character offsets into the original input text
and uses surrounding context (English, Hindi Devanagari, and Hinglish) to adjust
confidence and suppress false positives.
"""

from __future__ import annotations

import re

from app.detection.types import (
    DetectionCategory,
    DetectionSpan,
    EntityType,
    ValidationStatus,
)
from app.detection.validators.indian_ids import (
    is_plausible_dob,
    is_valid_aadhaar_candidate,
    is_valid_bank_account_candidate,
    is_valid_email,
    is_valid_ifsc,
    is_valid_indian_phone,
    is_valid_pan_format,
    is_valid_passport_candidate,
    is_valid_pin_code,
    is_valid_upi,
    is_valid_voter_id,
)

_CONTEXT_WINDOW = 48

_AADHAAR_CONTEXT = re.compile(
    r"(aadhaar|aadhar|adhaar|uidai|uid|आधार|आधार\s*नंबर|आधार\s*संख्या)",
    re.IGNORECASE,
)
_PAN_CONTEXT = re.compile(
    r"(\bpan\b|permanent\s+account|income\s+tax|पैन|पैन\s*नंबर|पैन\s*कार्ड)",
    re.IGNORECASE,
)
_PHONE_CONTEXT = re.compile(
    r"(phone|mobile|mob|call|contact|tel|whatsapp|cell|फ़ोन|फोन|मोबाइल|संपर्क|नंबर|number)",
    re.IGNORECASE,
)
_UPI_CONTEXT = re.compile(
    r"(upi|vpa|gpay|phonepe|paytm|bhim|payment|यूपीआई|भुगतान)",
    re.IGNORECASE,
)
_IFSC_CONTEXT = re.compile(
    r"(ifsc|branch|neft|rtgs|imps|आईएफएससी|बैंक)",
    re.IGNORECASE,
)
_BANK_CONTEXT = re.compile(
    r"(bank\s*(account|a/c|ac)|account\s*(no|num|number|#)|a/c|khata|खाता|खाता\s*संख्या|अकाउंट)",
    re.IGNORECASE,
)
_PASSPORT_CONTEXT = re.compile(
    r"(passport|pass\s*no|पासपोर्ट)",
    re.IGNORECASE,
)
_VOTER_CONTEXT = re.compile(
    r"(voter\s*id|epic|election|मतदाता|वोटर\s*आईडी|वोटर\s*कार्ड)",
    re.IGNORECASE,
)
_PIN_CONTEXT = re.compile(
    r"(pin\s*code|pincode|postal|zip|\bpin\b|पिन|पिन\s*कोड|डाक|address|पता|pata)",
    re.IGNORECASE,
)
_DOB_CONTEXT = re.compile(
    r"(dob|d\.o\.b|date\s+of\s+birth|birth\s*date|born\s+on|birthday|"
    r"जन्म\s*तिथि|जन्म\s*तारीख|janam\s*tithi|janm\s*din|janm)",
    re.IGNORECASE,
)

# Structured identifier patterns
_AADHAAR_RE = re.compile(r"(?<!\d)(?:[2-9]\d{3}[\s\-]?\d{4}[\s\-]?\d{4})(?!\d)")
_PAN_RE = re.compile(r"\b([A-Za-z]{5}\d{4}[A-Za-z])\b")
_PHONE_RE = re.compile(
    r"(?<![\w])(?:\+91[\s\-]?|91[\s\-]?|0)?([6-9]\d{4}[\s\-]?\d{5}|[6-9]\d{2}[\s\-]?\d{3}[\s\-]?\d{4}|[6-9]\d{9})(?!\d)"
)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,24}\b")
_UPI_RE = re.compile(r"(?<![\w.\-])([A-Za-z0-9.\-_]{2,64}@[A-Za-z]{2,32})(?![\w.\-])")
_IFSC_RE = re.compile(r"\b([A-Za-z]{4}0[A-Za-z0-9]{6})\b")
_BANK_ACCOUNT_RE = re.compile(r"(?<!\d)(\d{9,18})(?!\d)")
_PASSPORT_RE = re.compile(r"\b([A-Za-z]\d{7})\b")
_VOTER_ID_RE = re.compile(r"\b([A-Za-z]{3}\d{7})\b")
_PIN_CODE_RE = re.compile(r"(?<!\d)([1-9]\d{2}\s?\d{3})(?!\d)")
_DOB_RE = re.compile(r"\b(\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4}|\d{4}[/\-\.]\d{1,2}[/\-\.]\d{1,2})\b")


def _has_context(text: str, start: int, end: int, pattern: re.Pattern[str]) -> bool:
    left = max(0, start - _CONTEXT_WINDOW)
    right = min(len(text), end + _CONTEXT_WINDOW)
    return bool(pattern.search(text[left:right]))


class AadhaarRecognizer:
    """Detects Aadhaar number *candidates* (does not verify against UIDAI)."""

    name = "aadhaar_regex_verhoeff"

    def detect(self, text: str, *, language: str = "auto") -> list[DetectionSpan]:
        results: list[DetectionSpan] = []
        for match in _AADHAAR_RE.finditer(text):
            raw = match.group(0)
            format_ok, checksum_ok = is_valid_aadhaar_candidate(raw)
            if not format_ok:
                continue
            has_ctx = _has_context(text, match.start(), match.end(), _AADHAAR_CONTEXT)
            # Without either Verhoeff checksum or explicit context, skip ambiguous 12-digit numbers
            if not checksum_ok and not has_ctx:
                continue
            if checksum_ok and has_ctx:
                confidence, category, status = (
                    0.97,
                    DetectionCategory.STRUCTURED_IDENTIFIER,
                    ValidationStatus.CHECKSUM_VALID,
                )
            elif checksum_ok:
                confidence, category, status = (
                    0.82,
                    DetectionCategory.STRUCTURED_IDENTIFIER,
                    ValidationStatus.CHECKSUM_VALID,
                )
            else:
                confidence, category, status = (
                    0.68,
                    DetectionCategory.AMBIGUOUS_CANDIDATE,
                    ValidationStatus.CHECKSUM_INVALID,
                )
            results.append(
                DetectionSpan(
                    entity_type=EntityType.AADHAAR,
                    start=match.start(),
                    end=match.end(),
                    confidence=confidence,
                    recognizer=self.name,
                    category=category,
                    validation_status=status,
                    metadata={"has_context": has_ctx, "candidate_only": True},
                )
            )
        return results


class PanRecognizer:
    name = "pan_regex"

    def detect(self, text: str, *, language: str = "auto") -> list[DetectionSpan]:
        results: list[DetectionSpan] = []
        for match in _PAN_RE.finditer(text):
            raw = match.group(1)
            regex_ok, holder_ok = is_valid_pan_format(raw)
            if not regex_ok:
                continue
            has_ctx = _has_context(text, match.start(), match.end(), _PAN_CONTEXT)
            if holder_ok:
                confidence = 0.98 if has_ctx else 0.92
                status = ValidationStatus.FORMAT_VALID
                category = DetectionCategory.STRUCTURED_IDENTIFIER
            else:
                if not has_ctx:
                    continue
                confidence = 0.72
                status = ValidationStatus.FORMAT_CANDIDATE
                category = DetectionCategory.AMBIGUOUS_CANDIDATE
            results.append(
                DetectionSpan(
                    entity_type=EntityType.PAN,
                    start=match.start(1),
                    end=match.end(1),
                    confidence=confidence,
                    recognizer=self.name,
                    category=category,
                    validation_status=status,
                    metadata={"has_context": has_ctx, "holder_type_valid": holder_ok},
                )
            )
        return results


class IndianPhoneRecognizer:
    name = "indian_phone_regex"

    def detect(self, text: str, *, language: str = "auto") -> list[DetectionSpan]:
        results: list[DetectionSpan] = []
        for match in _PHONE_RE.finditer(text):
            raw = match.group(0)
            if not is_valid_indian_phone(raw):
                continue
            has_prefix = raw.strip().startswith(("+91", "91", "0"))
            has_ctx = _has_context(text, match.start(), match.end(), _PHONE_CONTEXT)
            if has_prefix or has_ctx:
                confidence = 0.94 if (has_prefix and has_ctx) else 0.88
            else:
                confidence = 0.72
            results.append(
                DetectionSpan(
                    entity_type=EntityType.PHONE,
                    start=match.start(),
                    end=match.end(),
                    confidence=confidence,
                    recognizer=self.name,
                    category=DetectionCategory.STRUCTURED_IDENTIFIER,
                    validation_status=ValidationStatus.FORMAT_VALID,
                    metadata={"has_context": has_ctx, "has_country_prefix": has_prefix},
                )
            )
        return results


class EmailRecognizer:
    name = "email_regex"

    def detect(self, text: str, *, language: str = "auto") -> list[DetectionSpan]:
        results: list[DetectionSpan] = []
        for match in _EMAIL_RE.finditer(text):
            raw = match.group(0)
            if not is_valid_email(raw):
                continue
            results.append(
                DetectionSpan(
                    entity_type=EntityType.EMAIL,
                    start=match.start(),
                    end=match.end(),
                    confidence=0.98,
                    recognizer=self.name,
                    category=DetectionCategory.STRUCTURED_IDENTIFIER,
                    validation_status=ValidationStatus.FORMAT_VALID,
                    metadata={},
                )
            )
        return results


class UpiRecognizer:
    name = "upi_regex"

    def detect(self, text: str, *, language: str = "auto") -> list[DetectionSpan]:
        results: list[DetectionSpan] = []
        for match in _UPI_RE.finditer(text):
            raw = match.group(1)
            format_ok, known_handle = is_valid_upi(raw)
            if not format_ok:
                continue
            has_ctx = _has_context(text, match.start(), match.end(), _UPI_CONTEXT)
            if not known_handle and not has_ctx:
                continue
            confidence = 0.96 if (known_handle and has_ctx) else (0.89 if known_handle else 0.75)
            results.append(
                DetectionSpan(
                    entity_type=EntityType.UPI,
                    start=match.start(1),
                    end=match.end(1),
                    confidence=confidence,
                    recognizer=self.name,
                    category=DetectionCategory.STRUCTURED_IDENTIFIER,
                    validation_status=(
                        ValidationStatus.FORMAT_VALID
                        if known_handle
                        else ValidationStatus.FORMAT_CANDIDATE
                    ),
                    metadata={"has_context": has_ctx, "known_handle": known_handle},
                )
            )
        return results


class IfscRecognizer:
    name = "ifsc_regex"

    def detect(self, text: str, *, language: str = "auto") -> list[DetectionSpan]:
        results: list[DetectionSpan] = []
        for match in _IFSC_RE.finditer(text):
            raw = match.group(1)
            if not is_valid_ifsc(raw):
                continue
            has_ctx = _has_context(text, match.start(), match.end(), _IFSC_CONTEXT)
            results.append(
                DetectionSpan(
                    entity_type=EntityType.IFSC,
                    start=match.start(1),
                    end=match.end(1),
                    confidence=0.96 if has_ctx else 0.85,
                    recognizer=self.name,
                    category=DetectionCategory.STRUCTURED_IDENTIFIER,
                    validation_status=ValidationStatus.FORMAT_VALID,
                    metadata={"has_context": has_ctx},
                )
            )
        return results


class BankAccountRecognizer:
    """Context-gated bank account number candidate recognizer."""

    name = "bank_account_context_regex"

    def detect(self, text: str, *, language: str = "auto") -> list[DetectionSpan]:
        results: list[DetectionSpan] = []
        for match in _BANK_ACCOUNT_RE.finditer(text):
            raw = match.group(1)
            if not is_valid_bank_account_candidate(raw):
                continue
            has_ctx = _has_context(text, match.start(), match.end(), _BANK_CONTEXT)
            if not has_ctx:
                continue
            results.append(
                DetectionSpan(
                    entity_type=EntityType.BANK_ACCOUNT,
                    start=match.start(1),
                    end=match.end(1),
                    confidence=0.84,
                    recognizer=self.name,
                    category=DetectionCategory.AMBIGUOUS_CANDIDATE,
                    validation_status=ValidationStatus.CONTEXT_VALIDATED,
                    metadata={"has_context": True, "candidate_only": True},
                )
            )
        return results


class PassportRecognizer:
    """Context-gated Indian passport identifier candidate recognizer."""

    name = "passport_context_regex"

    def detect(self, text: str, *, language: str = "auto") -> list[DetectionSpan]:
        results: list[DetectionSpan] = []
        for match in _PASSPORT_RE.finditer(text):
            raw = match.group(1)
            if not is_valid_passport_candidate(raw):
                continue
            has_ctx = _has_context(text, match.start(), match.end(), _PASSPORT_CONTEXT)
            if not has_ctx:
                continue
            results.append(
                DetectionSpan(
                    entity_type=EntityType.PASSPORT,
                    start=match.start(1),
                    end=match.end(1),
                    confidence=0.88,
                    recognizer=self.name,
                    category=DetectionCategory.STRUCTURED_IDENTIFIER,
                    validation_status=ValidationStatus.CONTEXT_VALIDATED,
                    metadata={"has_context": True, "candidate_only": True},
                )
            )
        return results


class VoterIdRecognizer:
    name = "voter_id_regex"

    def detect(self, text: str, *, language: str = "auto") -> list[DetectionSpan]:
        results: list[DetectionSpan] = []
        for match in _VOTER_ID_RE.finditer(text):
            raw = match.group(1)
            if not is_valid_voter_id(raw):
                continue
            has_ctx = _has_context(text, match.start(), match.end(), _VOTER_CONTEXT)
            results.append(
                DetectionSpan(
                    entity_type=EntityType.VOTER_ID,
                    start=match.start(1),
                    end=match.end(1),
                    confidence=0.93 if has_ctx else 0.78,
                    recognizer=self.name,
                    category=(
                        DetectionCategory.STRUCTURED_IDENTIFIER
                        if has_ctx
                        else DetectionCategory.AMBIGUOUS_CANDIDATE
                    ),
                    validation_status=(
                        ValidationStatus.CONTEXT_VALIDATED
                        if has_ctx
                        else ValidationStatus.FORMAT_CANDIDATE
                    ),
                    metadata={"has_context": has_ctx, "candidate_only": True},
                )
            )
        return results


class PinCodeRecognizer:
    """Context-gated Indian 6-digit PIN code recognizer."""

    name = "pin_code_context_regex"

    def detect(self, text: str, *, language: str = "auto") -> list[DetectionSpan]:
        results: list[DetectionSpan] = []
        for match in _PIN_CODE_RE.finditer(text):
            raw = match.group(1)
            if not is_valid_pin_code(raw):
                continue
            has_ctx = _has_context(text, match.start(), match.end(), _PIN_CONTEXT)
            if not has_ctx:
                continue
            results.append(
                DetectionSpan(
                    entity_type=EntityType.PIN_CODE,
                    start=match.start(1),
                    end=match.end(1),
                    confidence=0.86,
                    recognizer=self.name,
                    category=DetectionCategory.STRUCTURED_IDENTIFIER,
                    validation_status=ValidationStatus.CONTEXT_VALIDATED,
                    metadata={"has_context": True},
                )
            )
        return results


class DobRecognizer:
    """Context-gated date of birth candidate recognizer."""

    name = "dob_context_regex"

    def detect(self, text: str, *, language: str = "auto") -> list[DetectionSpan]:
        results: list[DetectionSpan] = []
        for match in _DOB_RE.finditer(text):
            raw = match.group(1)
            if not is_plausible_dob(raw):
                continue
            has_ctx = _has_context(text, match.start(), match.end(), _DOB_CONTEXT)
            if not has_ctx:
                continue
            results.append(
                DetectionSpan(
                    entity_type=EntityType.DOB,
                    start=match.start(1),
                    end=match.end(1),
                    confidence=0.88,
                    recognizer=self.name,
                    category=DetectionCategory.CONTEXTUAL_ENTITY,
                    validation_status=ValidationStatus.CONTEXT_VALIDATED,
                    metadata={"has_context": True},
                )
            )
        return results


def build_structured_recognizers() -> list[object]:
    """Return the default ordered list of deterministic Indian recognizers."""
    return [
        AadhaarRecognizer(),
        PanRecognizer(),
        IndianPhoneRecognizer(),
        EmailRecognizer(),
        UpiRecognizer(),
        IfscRecognizer(),
        BankAccountRecognizer(),
        PassportRecognizer(),
        VoterIdRecognizer(),
        PinCodeRecognizer(),
        DobRecognizer(),
    ]
