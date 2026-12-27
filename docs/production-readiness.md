# AEGIS / DPDP Shield — Production Readiness & Known Limitations

## Hardening Implemented
- Backend: tenant-derived API key auth (`HMAC-SHA-256`), composite PostgreSQL FKs, `AES-256-GCM` vault with unique nonces + AAD, fail-closed policy/gateway/multimodal inspection, security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`), non-root Docker runtime user (`appuser`).
- Frontend: `poweredByHeader: false`, security response headers in `next.config.mjs`, standalone non-root Docker build (`nextjs`), API key stored only in browser `sessionStorage` (never hardcoded), zero decrypted vault values or secrets exposed.
- Infrastructure: Docker Compose binds only `127.0.0.1` for backend (`8000`) and frontend (`3000`); PostgreSQL, Redis, Qdrant, and Celery stay on internal bridge network.

## Honest Remaining Items Before Public Production
- **Next.js CVE advisory:** `npm install` flagged `next@15.1.6` for `CVE-2025-66478`; upgrade to the latest patched Next.js 15.x release before internet-facing deployment.
- **TLS & reverse proxy:** Terminate TLS via Caddy/Nginx in front of remote self-hosted deployments.
- **External provider retention:** Mistral AI logs/backups remain outside DPDP Shield's control; verify DPA terms.
- **Bundled OCR / Indic NER:** Optional `en_core_web_sm` and OCR engines are pluggable and not bundled in default offline images.
- **Team / RBAC admin APIs:** Operator account management endpoints are not yet exposed by the FastAPI backend.
