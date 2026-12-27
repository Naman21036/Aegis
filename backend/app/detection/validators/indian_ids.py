"""Deterministic validators for Indian structured personal identifiers.

Note: Format and checksum validation establish *structural candidacy* only.
They do NOT verify an identifier against any government or bank database.
"""

from __future__ import annotations

import re
from datetime import datetime

# Verhoeff multiplication table (d)
_VERHOEFF_D = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)

# Verhoeff permutation table (p)
_VERHOEFF_P = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)

_PAN_HOLDER_TYPES = frozenset("ABCFGHLJPT")
_COMMON_UPI_HANDLES = frozenset(
    {
        "upi",
        "ybl",
        "okhdfcbank",
        "okaxis",
        "oksbi",
        "okicici",
        "ibl",
        "axl",
        "paytm",
        "apl",
        "fbl",
        "icici",
        "sbi",
        "hdfcbank",
        "axisbank",
        "kotak",
        "pnb",
        "boi",
        "unionbank",
        "indus",
        "federal",
        "barodampay",
        "jio",
        "airtel",
        "freecharge",
        "phonepe",
        "gpay",
        "slice",
        "jupiter",
        "fam",
    }
)
_EMAIL_TLDS_COMMON = frozenset({"com", "in", "org", "net", "edu", "gov", "co", "io", "ai"})


def digits_only(value: str) -> str:
    """Return only ASCII digits from a candidate string."""
    return re.sub(r"\D", "", value)


def verify_verhoeff(digits: str) -> bool:
    """Validate a numeric string with the Verhoeff checksum algorithm."""
    if not digits.isdigit():
        return False
    checksum = 0
    for idx, ch in enumerate(reversed(digits)):
        checksum = _VERHOEFF_D[checksum][_VERHOEFF_P[idx % 8][int(ch)]]
    return checksum == 0


def is_valid_aadhaar_candidate(raw: str) -> tuple[bool, bool]:
    """Check Aadhaar 12-digit format and Verhoeff checksum.

    Returns (format_ok, checksum_ok). Does not verify identity with UIDAI.
    """
    cleaned = digits_only(raw)
    if len(cleaned) != 12:
        return False, False
    if cleaned[0] in ("0", "1"):
        return False, False
    # Reject trivial repeated sequences (e.g. 999999999999)
    if len(set(cleaned)) == 1:
        return False, False
    return True, verify_verhoeff(cleaned)


def is_valid_pan_format(raw: str) -> tuple[bool, bool]:
    """Validate PAN format and 4th-character holder type indicator.

    Returns (regex_valid, holder_type_valid).
    """
    cleaned = raw.strip().upper()
    if not re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", cleaned):
        return False, False
    return True, cleaned[3] in _PAN_HOLDER_TYPES


def is_valid_indian_phone(raw: str) -> bool:
    """Validate an Indian 10-digit mobile number with optional +91/91/0 prefix."""
    cleaned = digits_only(raw)
    if cleaned.startswith("91") and len(cleaned) == 12:
        cleaned = cleaned[2:]
    elif cleaned.startswith("0") and len(cleaned) == 11:
        cleaned = cleaned[1:]
    if len(cleaned) != 10:
        return False
    if cleaned[0] not in "6789":
        return False
    return len(set(cleaned)) != 1


def is_valid_ifsc(raw: str) -> bool:
    """Validate Indian IFSC format: 4 alpha bank code + '0' + 6 alphanumeric branch."""
    cleaned = raw.strip().upper()
    return bool(re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", cleaned))


def is_valid_upi(raw: str) -> tuple[bool, bool]:
    """Validate UPI VPA format (local@handle).

    Returns (format_ok, known_handle). Excludes obvious email domains.
    """
    cleaned = raw.strip().lower()
    if "@" not in cleaned or cleaned.count("@") != 1:
        return False, False
    local, handle = cleaned.split("@", 1)
    if not re.fullmatch(r"[a-z0-9.\-_]{2,64}", local):
        return False, False
    if not re.fullmatch(r"[a-z]{2,32}", handle):
        return False, False
    if "." in handle:
        return False, False
    if handle in _EMAIL_TLDS_COMMON:
        return False, False
    return True, handle in _COMMON_UPI_HANDLES


def is_valid_email(raw: str) -> bool:
    """Validate standard email syntax."""
    cleaned = raw.strip()
    if len(cleaned) > 254:
        return False
    return bool(re.fullmatch(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,24}", cleaned))


def is_valid_bank_account_candidate(raw: str) -> bool:
    """Check bank account length (9-18 digits) excluding trivial sequences."""
    cleaned = digits_only(raw)
    if not (9 <= len(cleaned) <= 18):
        return False
    return len(set(cleaned)) != 1


def is_valid_passport_candidate(raw: str) -> bool:
    """Validate Indian passport number format: 1 uppercase letter + 7 digits."""
    cleaned = raw.strip().upper()
    return bool(re.fullmatch(r"[A-Z][0-9]{7}", cleaned))


def is_valid_voter_id(raw: str) -> bool:
    """Validate Indian EPIC voter ID format: 3 uppercase letters + 7 digits."""
    cleaned = raw.strip().upper()
    return bool(re.fullmatch(r"[A-Z]{3}[0-9]{7}", cleaned))


def is_valid_pin_code(raw: str) -> bool:
    """Validate Indian 6-digit postal PIN code (cannot start with 0)."""
    cleaned = digits_only(raw)
    if len(cleaned) != 6 or cleaned[0] == "0":
        return False
    return len(set(cleaned)) > 1


def is_plausible_dob(raw: str) -> bool:
    """Validate plausible calendar date string for DOB candidate."""
    candidate = raw.strip().replace(".", "/").replace("-", "/")
    for fmt in ("%d/%m/%Y", "%Y/%m/%d", "%d/%m/%y"):
        try:
            dt = datetime.strptime(candidate, fmt)
            if 1900 <= dt.year <= datetime.now().year:
                return True
        except ValueError:
            continue
    return False
