# DPDP Shield — Phase 2 Detection Evaluation Report

**Dataset:** `backend/eval/synthetic_corpus_v1.json` (version `1.0.0-synthetic`, 26 synthetic samples: 20 positive, 6 negative/adversarial; **zero real personal data**)
**Runner:** `python -m eval.evaluate` (executed from `backend/`)
**Runtime Configuration:** `presidio-analyzer 2.2.366`, `spacy 3.8.21`, optional `en_core_web_sm` **not installed locally** (`nlp_status: "unavailable"`, degraded mode evaluated honestly)
**Match Criterion:** Exact entity type + >=80% bidirectional character-span overlap.

> **Important:** These numbers measure the Phase 2 baseline on a small **synthetic** corpus without the optional `en_core_web_sm` model loaded. They do **not** represent production accuracy on arbitrary real-world text.

---

## 1. Overall Measured Metrics

| Metric | Value |
| :--- | :--- |
| True Positives (TP) | `39` |
| False Positives (FP) | `1` |
| False Negatives (FN) | `2` |
| **Precision** | **`0.9750`** |
| **Recall** | **`0.9512`** |
| **F1 Score** | **`0.9630`** |
| **False Negative Rate (FNR)** | **`0.0488`** |
| **Negative Sample FPR** | **`0.0000`** (`0 / 6` negative samples triggered FP) |

---

## 2. Per-Entity Measured Metrics

| Entity Type | TP | FP | FN | Precision | Recall | F1 | FNR |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `AADHAAR` | 4 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 |
| `ADDRESS` | 0 | 1 | 1 | 0.0000 | 0.0000 | 0.0000 | 1.0000 |
| `BANK_ACCOUNT` | 3 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 |
| `DOB` | 3 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 |
| `EMAIL` | 3 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 |
| `IFSC` | 2 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 |
| `LOCATION` | 6 | 0 | 1 | 1.0000 | 0.8571 | 0.9231 | 0.1429 |
| `PAN` | 3 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 |
| `PASSPORT` | 1 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 |
| `PERSON` | 4 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 |
| `PHONE` | 4 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 |
| `PIN_CODE` | 3 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 |
| `UPI` | 2 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 |
| `VOTER_ID` | 1 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 |

---

## 3. Per-Language Measured Metrics

| Language | TP | FP | FN | Precision | Recall | F1 | FNR |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `en` | 20 | 0 | 1 | 1.0000 | 0.9524 | 0.9756 | 0.0476 |
| `hi` (Devanagari) | 9 | 0 | 0 | 1.0000 | 1.0000 | 1.0000 | 0.0000 |
| `hinglish` | 10 | 1 | 1 | 0.9091 | 0.9091 | 0.9091 | 0.0909 |

---

## 4. Latency Benchmarks

| Workload | Measured Latency |
| :--- | :--- |
| Corpus mean | `0.632 ms` |
| Corpus p50 | `0.227 ms` |
| Corpus p95 | `0.700 ms` |
| Corpus max | `7.696 ms` |
| Multi-paragraph text (`1,832` chars, 10-run mean) | `7.283 ms` |

---

## 5. Error Analysis & Known Limitations

### Observed Errors (After Iteration)
Prior to refinement, the initial run produced **F1 = 0.8889** (`TP=36, FP=4, FN=5`). Fixing English/Hindi stopword boundaries in `MultilingualCueRecognizer` and adding context-priority tie-breaking between `BANK_ACCOUNT` and `AADHAAR` in `resolver.py` raised overall F1 to **`0.9630`**:

1. **`en-07` (`FN: ADDRESS`):** `PIN_CODE` (`411001`) has higher overlap priority than `ADDRESS`, so the resolver retained `PIN_CODE` and suppressed the enclosing `ADDRESS` span (preserving `overlapping_types: ["ADDRESS"]` in metadata).
2. **`hl-04` (`FP: ADDRESS`, `FN: LOCATION`):** In `"pata: Sector 18 Noida"`, the `ADDRESS` span (`Sector 18 Noida`) won overlap resolution over the nested `LOCATION` (`Noida`).

### Known Limitations
- **Small synthetic corpus:** 26 samples validate core behavior and regressions; a much larger annotated EN/HI/Hinglish dataset is required before claiming statistical generalization.
- **No loaded NER model in default offline run:** Without `en_core_web_sm` (or a dedicated Indic NER transformer), unintroduced person names and rare locations are missed.
- **Overlapping compound addresses:** Nested `LOCATION`/`PIN_CODE` vs. `ADDRESS` spans require policy-level preference rules (Phase 5).
- **Obfuscation & typos:** Deliberate spacing/character substitution (e.g., homoglyphs, spelled-out digits) can evade deterministic regexes.
