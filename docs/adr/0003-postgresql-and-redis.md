# ADR 0003: PostgreSQL and Redis as Core Data Stores

- **Status:** Accepted (Phase 0)

## Context
DPDP Shield requires durable relational storage with strong isolation constraints (composite foreign keys, unique constraints, transactions) for tenants, sessions, encrypted token mappings, policies, audit metadata, and erasure workflows. It also requires fast ephemeral storage for rate limiting, short-lived state, and Celery background queues.

## Decision
Use **PostgreSQL** (via SQLAlchemy + Alembic) as the primary persistent relational database and **Redis** for caching, rate limiting, ephemeral state, and Celery broker/result queues (logical DBs separated: `0` cache/state, `1` broker, `2` results). Introduce **Qdrant** only when Phase 7 (RAG) begins.

## Rationale
- PostgreSQL natively enforces composite foreign keys, uniqueness under concurrency, transactional upserts, and optional Row-Level Security (RLS).
- Redis is lightweight, well-supported with FastAPI and Celery, and self-hosted cleanly in Docker Compose.
- Deferring Qdrant until Phase 7 avoids running unused services in early phases.

## Alternatives Considered
- **SQLite:** Rejected for production-like concurrency, composite FK ergonomics, and multi-worker Celery access.
- **Document store (e.g., MongoDB):** Rejected because strict tenant/session relational integrity and transactional token creation fit relational modeling far better.

## Consequences
- **Positive:** Strong consistency, clear schema migrations via Alembic, mature tooling and backup support.
- **Negative:** Two core stateful services to operate and back up; Redis must be secured on an internal network and cleaned up during erasure.
