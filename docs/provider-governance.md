# DPDP Shield — Provider Governance & Live Verification (Phase 5)

**Modules:** `app/services/provider_governance.py`, `app/api/providers.py`

## Governance Controls (Resolving Phase 4 Limitation 2)
- Tracks per-tenant `enabled`, `approved`, `supported_classifications`, `supports_vision`, `retention_status` (`unknown | verified_from_docs | verified_contract | admin_configured`), `retention_notes`, `external_processing_acknowledged`, `config_version`, and `last_verified_at`.
- Enforced at runtime in `AIGatewayOrchestrator` before any outbound call.
- Default `retention_status` is explicitly **`unknown`** — DPDP Shield never fabricates provider retention guarantees or promises deletion inside Mistral's logs/backups.
- Endpoints: `GET/PATCH /v1/providers/{provider_name}/governance`, `POST /v1/providers/{provider_name}/verify`.

## Live Mistral Verification (Resolving Phase 4 Limitation 1)
- Reuses `MistralProviderAdapter` with a synthetic prompt only (zero real PII).
- Opt-in pytest test is skipped by default unless **both** `RUN_LIVE_MISTRAL_TESTS=1` and `MISTRAL_API_KEY` are set:
  ```bash
  RUN_LIVE_MISTRAL_TESTS=1 MISTRAL_API_KEY=<key> pytest tests/test_phase5_governance_and_multimodal.py -k live
  ```
- A passing connectivity test does **not** prove zero provider-side logging or retention.
