# ADR 0001: Modular Monolith Architecture

- **Status:** Accepted (Phase 0)

## Context
DPDP Shield combines multiple distinct responsibilities: PII detection, deterministic policy enforcement, session management, encrypted token vaulting, AI gateway routing, audit recording, and distributed erasure. The initial product is being built for solo/small-team execution with a clear roadmap across nine phases.

## Decision
Implement the backend as a **modular monolith** in Python 3.12+ (FastAPI), enforcing strict internal package boundaries (`detection/`, `privacy/`, `session/`, `vault/`, `gateway/`, `audit/`, `erasure/`, `rag/`). Background tasks (Phase 6+) run via Celery workers sharing the same codebase and domain modules.

## Rationale
- Minimizes operational, deployment, and debugging complexity while keeping privacy boundaries strict.
- Enables atomic PostgreSQL transactions across session entity registration and token vault writes.
- Allows modules to be tested independently and extracted into separate services later only if scaling or isolation needs justify it.

## Alternatives Considered
- **Premature microservices:** Rejected due to network latency, distributed transaction complexity across session/vault operations, higher ops burden, and slower iteration for a solo/early-stage build.
- **Unstructured single-module API:** Rejected because mixing detection, policy, vaulting, and provider logic increases the risk of privacy bypass bugs.

## Consequences
- **Positive:** Fast local development, simpler deployment, strong transactional consistency, clear internal ownership boundaries.
- **Negative:** Requires discipline (imports/tests) to keep module boundaries clean; compute-heavy NLP/NER shares process resources until/unless split out.
