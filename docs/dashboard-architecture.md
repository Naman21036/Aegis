# AEGIS — Dashboard Architecture & API Integration Map (Phase 8)

All 13 routes live under `frontend/app/dashboard/` using Next.js App Router + TypeScript + Tailwind CSS + TanStack Query + Recharts:

| Route | Backend APIs Consumed | Notes |
| :--- | :--- | :--- |
| `/dashboard/overview` | `GET /v1/health`, `GET /v1/audit/events`, `GET /v1/erasure` | Live KPIs, entity & action charts, recent activity |
| `/dashboard/gateway` | `GET /v1/audit/events` | Searchable request table linking to lineage |
| `/dashboard/analytics` | `GET /v1/audit/events` | Real p50/p95 latency & outcome distributions |
| `/dashboard/detection` | `POST /v1/detect` | Synthetic sandbox inspector (metadata only) |
| `/dashboard/sessions` | `POST/GET/DELETE /v1/sessions`, `GET /v1/sessions/{id}/entities` | Pseudonymous metadata only; never vault plaintext |
| `/dashboard/policies` | `GET/POST /v1/policies`, `/versions`, `/activate`, `/deactivate` | Full versioned policy administration |
| `/dashboard/lineage` | `GET /v1/audit/requests/{request_id}` | Ordered stage-by-stage trace |
| `/dashboard/erasure` | `GET/POST /v1/erasure`, `/manifest`, `/tasks`, `/retry` | Confirmation required for destructive actions |
| `/dashboard/rag` | `GET/POST/DELETE /v1/rag/documents`, `POST /v1/rag/search` | Sanitized ingestion & ACL-gated search |
| `/dashboard/providers` | `GET/PATCH /v1/providers/mistral/governance`, `POST /verify` | Retention warnings + opt-in verification |
| `/dashboard/infrastructure` | `GET /v1/health`, `GET /v1/rag/health`, `GET /v1/metrics` | Live service health + Prometheus snippet |
| `/dashboard/team` | — | Explicitly documents unexposed user/RBAC admin endpoints |
| `/dashboard/settings` | — | `sessionStorage` API key + base URL + dark/light theme |
