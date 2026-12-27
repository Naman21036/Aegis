# DPDP Shield — Indian PII Detection Engine

**Status:** Phase 2 Implemented & Evaluated (No Masking, Tokenization, or Policy Enforcement Yet)
**Module Path:** `backend/app/detection/`
**Endpoint:** `POST /v1/detect` (tenant-authenticated, requires `pii:detect` scope)

> **Important Positioning:** Format and checksum checks establish **structural candidacy**, never government or bank verification (for example, a Verhoeff-valid 12-digit number is **not** proof of a valid UIDAI Aadhaar). No LLM is used for PII detection.

---

## 1. Detection Architecture

```mermaid
flowchart LR
    IN["Input Text\n(EN / HI / Hinglish)"] --> NORM["Length-Preserving\nNFC Normalization"]
    NORM --> STRUCT["Structured Indian\nIdentifier Recognizers\n(11 deterministic recognizers)"]
    NORM --> CUE["Multilingual Context Cue\nRecognizer\n(EN / Devanagari / Hinglish)"]
    NORM --> NLP["Optional Presidio + spaCy\nNER Adapter\n(Loaded once at startup)"]
    STRUCT --> RES["Resolver\n(Dedup, Confidence Norm,\nOverlap & Ambiguity Notes)"]
    CUE --> RES
    NLP --> RES
    RES --> OUT["Ordered DetectionSpan List\n(Exact original offsets,\nno raw PII in logs/metadata)"]
```

### Separation of Concerns
- **Detection** returns structured spans (`entity_type`, `start`, `end`, `confidence`, `recognizer`, `category`, `validation_status`, safe `metadata`).
- **Policy decisions, masking, redaction, and session-scoped tokenization** are strictly deferred to later phases.
- **No external LLM calls** are made during detection.

---

## 2. Recognizer Responsibilities

| Recognizer | Module | Category | Entities |
| :--- | :--- | :--- | :--- |
| `AadhaarRecognizer` | `recognizers/structured.py` | `STRUCTURED_IDENTIFIER` / `AMBIGUOUS_CANDIDATE` | `AADHAAR` (Verhoeff + context gating) |
| `PanRecognizer` | `recognizers/structured.py` | `STRUCTURED_IDENTIFIER` / `AMBIGUOUS_CANDIDATE` | `PAN` (regex + 4th-char holder type) |
| `IndianPhoneRecognizer` | `recognizers/structured.py` | `STRUCTURED_IDENTIFIER` | `PHONE` (`+91`/`91`/`0` + 10 digits `[6-9]`) |
| `EmailRecognizer` | `recognizers/structured.py` | `STRUCTURED_IDENTIFIER` | `EMAIL` |
| `UpiRecognizer` | `recognizers/structured.py` | `STRUCTURED_IDENTIFIER` | `UPI` (known handles + context; excludes email TLDs) |
| `IfscRecognizer` | `recognizers/structured.py` | `STRUCTURED_IDENTIFIER` | `IFSC` (`[A-Z]{4}0[A-Z0-9]{6}`) |
| `BankAccountRecognizer` | `recognizers/structured.py` | `AMBIGUOUS_CANDIDATE` | `BANK_ACCOUNT` (9–18 digits, context-gated) |
| `PassportRecognizer` | `recognizers/structured.py` | `STRUCTURED_IDENTIFIER` | `PASSPORT` (`[A-Z]\d{7}`, context-gated) |
| `VoterIdRecognizer` | `recognizers/structured.py` | `STRUCTURED_IDENTIFIER` / `AMBIGUOUS_CANDIDATE` | `VOTER_ID` (EPIC `[A-Z]{3}\d{7}`) |
| `PinCodeRecognizer` | `recognizers/structured.py` | `STRUCTURED_IDENTIFIER` | `PIN_CODE` (6 digits, context-gated) |
| `DobRecognizer` | `recognizers/structured.py` | `CONTEXTUAL_ENTITY` | `DOB` (calendar-valid date, context-gated) |
| `MultilingualCueRecognizer` | `recognizers/contextual.py` | `CONTEXTUAL_ENTITY` | `PERSON`, `LOCATION`, `ADDRESS` (EN, Hindi Devanagari, Hinglish) |
| `PresidioSpacyRecognizer` | `recognizers/contextual.py` | `CONTEXTUAL_ENTITY` | `PERSON`, `LOCATION` (optional English NER, loaded once) |

---

## 3. Overlap Resolution & Confidence Semantics

Implemented in `app/detection/resolver.py`:
- Confidence scores are clamped to `[0.0, 1.0]` and rounded to 4 decimals.
- Exact duplicate `(entity_type, start, end)` detections keep the highest-ranked recognizer.
- Context-backed `BANK_ACCOUNT` candidates outrank uncontextualized 12-digit `AADHAAR` candidates to avoid misclassifying bank accounts near `account`/`khata` cues.
- Suppressed overlapping types are preserved inside safe metadata (`overlapping_types`, and `ambiguous: true` when scores are within `0.10` and the suppressed candidate is not purely contextual).
- Output is deterministically sorted by `(start, end, entity_type)`.

---

## 4. Model Requirements, Configuration & Graceful Degradation

| Env Variable | Default | Purpose |
| :--- | :--- | :--- |
| `ENABLE_NLP_DETECTION` | `true` | Enables optional Presidio + spaCy NER adapter |
| `SPACY_MODEL_NAME` | `en_core_web_sm` | Local spaCy model loaded once at startup (no auto-downloads) |
| `MAX_DETECT_TEXT_CHARS` | `50000` | Maximum text length accepted by `POST /v1/detect` |

- **Packages installed:** `presidio-analyzer 2.2.366`, `spacy 3.8.21`.
- **No automatic downloads:** Models are never downloaded during startup or requests.
- **Degraded mode transparency:** If `en_core_web_sm` is not installed locally, `DetectionEngine` keeps running deterministic and multilingual cue recognizers and explicitly reports `nlp_status: "unavailable"` and `degraded: true` in the API response.
- **Hugging Face Transformers:** Not integrated in Phase 2 because the deterministic + cue + optional spaCy baseline already handles structured IDs with sub-millisecond latency without adding multi-hundred-MB memory overhead or GPU requirements.

---

## 5. API Integration (`POST /v1/detect`)

- **Auth:** Bearer API key (`pii:detect` scope required).
- **Privacy-safe logging:** Logs only `tenant_id`, `entity_count`, `entity_types`, `language`, `nlp_status`, `degraded`, and `latency_ms` — never raw request text or matched values.
- **Size limits:** Rejects oversized JSON body (`413`) and oversized `text` (`413 text_too_large`).
- **Response:** Returns normalized spans referencing exact offsets in the caller's original string; never echoes `text`.
