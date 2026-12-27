# DPDP Shield — Security Model Summary

Consolidates the enforced controls across Phases 0–5:
- **Tenant & Session Isolation:** API-key-derived `tenant_id`, composite foreign keys in PostgreSQL, generic `404` on cross-tenant/cross-user access.
- **Cryptography:** Keyed `HMAC-SHA-256` API-key digests & domain-separated entity fingerprints; `AES-256-GCM` vault with unique 96-bit nonces and AAD binding; external versioned keys.
- **Deterministic Enforcement:** Phase 2 detection → Phase 5 deterministic policy engine → Phase 3 tokenization → outbound leak check → provider governance → untrusted response scan. Zero LLM policy authority.
- **Multimodal & SSRF:** Real image validation, fail-closed OCR gate, private/loopback/link-local IP blocking, disabled redirects.
- **Known Limitations:** Third-party provider retention remains external (DPDP Shield cannot delete Mistral logs/backups); offline backups retain deleted data until expiry/key retirement; OCR binary is pluggable and not bundled by default.

See [`architecture.md`](architecture.md) and [`threat-model.md`](threat-model.md) for full details.
