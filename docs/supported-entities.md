# DPDP Shield — Supported Entity Types

| Entity Type | Category | Validation Statuses | Context Required? | EN / HI / Hinglish Support |
| :--- | :--- | :--- | :--- | :--- |
| `AADHAAR` | `STRUCTURED_IDENTIFIER` / `AMBIGUOUS_CANDIDATE` | `CHECKSUM_VALID` (Verhoeff), `CHECKSUM_INVALID` | Yes if checksum invalid | Yes (EN, `आधार`, `aadhar`/`uid`) |
| `PAN` | `STRUCTURED_IDENTIFIER` / `AMBIGUOUS_CANDIDATE` | `FORMAT_VALID` (regex + holder type), `FORMAT_CANDIDATE` | Yes if holder char non-standard | Yes (EN, `पैन`) |
| `PHONE` | `STRUCTURED_IDENTIFIER` | `FORMAT_VALID` | Boosts confidence | Yes (EN, `फ़ोन`/`मोबाइल`, Hinglish) |
| `EMAIL` | `STRUCTURED_IDENTIFIER` | `FORMAT_VALID` | No | Script-independent |
| `UPI` | `STRUCTURED_IDENTIFIER` | `FORMAT_VALID` (known handle), `FORMAT_CANDIDATE` | Yes for unknown handles | Yes (EN, `यूपीआई`, Hinglish) |
| `IFSC` | `STRUCTURED_IDENTIFIER` | `FORMAT_VALID` | Boosts confidence | Yes (EN, `आईएफएससी`/`बैंक`) |
| `BANK_ACCOUNT` | `AMBIGUOUS_CANDIDATE` | `CONTEXT_VALIDATED` | **Yes** | Yes (EN, `खाता`, `khata`) |
| `PASSPORT` | `STRUCTURED_IDENTIFIER` | `CONTEXT_VALIDATED` | **Yes** | Yes (EN, `पासपोर्ट`) |
| `VOTER_ID` | `STRUCTURED_IDENTIFIER` / `AMBIGUOUS_CANDIDATE` | `CONTEXT_VALIDATED`, `FORMAT_CANDIDATE` | Boosts confidence | Yes (EN, `मतदाता`/`वोटर`) |
| `PIN_CODE` | `STRUCTURED_IDENTIFIER` | `CONTEXT_VALIDATED` | **Yes** | Yes (EN, `पिन`/`पता`, `pata`) |
| `DOB` | `CONTEXTUAL_ENTITY` | `CONTEXT_VALIDATED` | **Yes** (calendar check) | Yes (EN, `जन्म तिथि`, `janam tithi`) |
| `PERSON` | `CONTEXTUAL_ENTITY` | `CONTEXT_VALIDATED` / `UNVALIDATED` | Cue or optional spaCy NER | Cue: EN, HI, Hinglish; spaCy: EN only |
| `LOCATION` | `CONTEXTUAL_ENTITY` | `CONTEXT_VALIDATED` / `UNVALIDATED` | Gazetteer or optional spaCy NER | EN + major Devanagari cities/states |
| `ADDRESS` | `CONTEXTUAL_ENTITY` | `CONTEXT_VALIDATED` | **Yes** | EN, `पता`, `pata` |

### Key Caveats
1. Format/checksum validation does **not** confirm existence in UIDAI, Income Tax, Election Commission, Passport, or banking registries.
2. `BANK_ACCOUNT`, `PASSPORT`, `PIN_CODE`, and `DOB` require nearby context to keep false positives low on ordinary numbers and dates.
3. Unintroduced names without context cues require a loaded NER model (`en_core_web_sm` for English; multilingual/Indic NER deferred for future evaluation).
