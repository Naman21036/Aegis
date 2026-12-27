# DPDP Shield

## Complete Product, Architecture, Technology and Development Plan

**Project category:** AI privacy infrastructure\
**Product name:** DPDP Shield\
**Architecture:** Self-hosted modular monolith\
**Primary language:** Python\
**Primary LLM provider:** Mistral AI\
**Deployment approach:** Docker Compose on a local machine or
self-hosted server\
**Development roadmap:** Phase 0 through Phase 8

------------------------------------------------------------------------

# 1. Executive summary

DPDP Shield is a privacy gateway for applications that use large
language models. It sits between an application and its AI providers.
Before information is sent to an external model, DPDP Shield inspects
the request, detects personal information, applies configurable privacy
policies, and forwards a sanitized version.

A central capability is **session-scoped pseudonymization**. Within one
conversation session, the same entity is represented by a consistent
pseudonymous token. The original value is stored separately in an
encrypted vault, scoped to the tenant and session. Another session
cannot access that mapping. This lets the AI application preserve
conversational references without routinely exposing original
identifiers to the external LLM.

The platform also includes response scanning, privacy policy management,
audit metadata, data lineage, a distributed erasure workflow and, later,
privacy-aware retrieval-augmented generation (RAG).

**Product positioning:** DPDP Shield is intended to provide DPDP-aligned
privacy controls. It is not a legal certification or a guarantee of
compliance. Technical masking and pseudonymization do not replace lawful
processing, notices, consent where required, organisational
accountability, retention obligations or legal review.

------------------------------------------------------------------------

# 2. Product vision and core promise

**Vision:** Let developers add a privacy enforcement layer to existing
AI applications without rebuilding their entire application.

**Core promise:** Inspect and minimize personal information before it
reaches an external AI provider, while preserving the context needed for
the task.

A developer should be able to route an AI request through DPDP Shield
rather than directly to an LLM provider. The gateway applies the
organisation's privacy policy, records safe audit metadata and returns a
checked response.

## Product pillars

1.  **Identity isolation:** SessionVault, encrypted mappings and
    session-scoped pseudonyms.
2.  **AI privacy enforcement:** PII detection, policy decisions,
    sanitization, provider routing and response scanning.
3.  **Data lifecycle management:** Privacy audit, data lineage,
    retention and distributed erasure.

------------------------------------------------------------------------

# 3. Goals

1.  Detect Indian personal information in English, Hindi and Hinglish
    text.
2.  Detect structured identifiers using deterministic recognizers and
    contextual entities using NLP.
3.  Apply configurable actions: allow, mask, redact, tokenize, block or
    review.
4.  Maintain consistent entity tokens within a session.
5.  Prevent mappings from being accessed across sessions, users or
    tenants.
6.  Keep original values out of external LLM requests and ordinary logs
    when policy requires protection.
7.  Inspect full conversation history, supported tool arguments and
    retrieved content.
8.  Scan model responses before returning them to the client.
9.  Provide auditable policy decisions without storing raw PII in
    ordinary audit events.
10. Coordinate deletion across integrated storage systems.
11. Provide a developer-friendly API and an administrative dashboard.
12. Measure detection quality, privacy leakage, latency, reliability and
    erasure outcomes.

## Non-goals for the initial release

-   No claim of legal certification or guaranteed DPDP compliance.
-   No guarantee of deletion from third-party LLM provider internal
    logs, backups or systems.
-   No custom foundation model.
-   No support for every provider, database, document format or cloud
    service in the first release.
-   No automatic exposure of original identifiers to an LLM.
-   No assumption that every name, location or date must always be
    masked. Policies determine actions.
-   No premature microservices or Kubernetes deployment.
-   No use of an LLM as the authority for security policy decisions.

------------------------------------------------------------------------

# 4. Core concepts and terminology

## 4.1 Tenant

An organisation or application owner using DPDP Shield. Every API
credential, user reference, session, policy and audit event belongs to a
tenant.

## 4.2 User

An application-level subject identifier supplied by the integrating
application. Store only what is needed and scope it to the tenant.

## 4.3 Session

A bounded conversation or workflow with an opaque identifier, tenant
ownership, user ownership, lifecycle status and expiry policy.

## 4.4 Session entity registry

Stores pseudonymous entity metadata for one session: token, entity type,
confidence, occurrence count and safe relationships. It should not need
plaintext original values for ordinary context handling.

## 4.5 Token vault

Stores the relationship between a session token and its original value
in encrypted form. Access is restricted to explicitly authorised backend
operations.

## 4.6 Pseudonymization

Replacing an original value with a stable token, such as `PERSON_001`,
within the relevant session. This is reversible only through an
authorised vault operation. It is not irreversible anonymization.

## 4.7 Privacy policy

A versioned set of rules that decides what happens to detected
information based on entity type, confidence, tenant, purpose,
destination and operation.

## 4.8 Erasure request

A tracked workflow to remove or restrict relevant data in integrated
systems, subject to applicable retention requirements and legal holds.

------------------------------------------------------------------------

# 5. Example: session-scoped privacy in practice

A user starts Session A and sends:

-   "My name is Rahul Sharma and I live in Jaipur."
-   "My Aadhaar number is 1234 5678 9012."
-   "Can you help Rahul update his address?"

The system may produce these session-specific mappings:

  Original value      Session A token
  ------------------- -----------------
  Rahul Sharma        PERSON_001
  Jaipur              CITY_001
  Aadhaar candidate   AADHAAR_001

The external LLM receives a sanitized conversation:

-   "My name is PERSON_001 and I live in CITY_001."
-   "My Aadhaar number is AADHAAR_001."
-   "Can you help PERSON_001 update his address?"

The session registry allows the same entity to reuse the same token in
later messages. If Session B contains the same real person, it has a
separate mapping namespace and separate encrypted mapping. A token label
may coincidentally look the same in two sessions, but the mapping key
and access boundary are different. Never derive a globally stable token
from the original PII.

The LLM can preserve pseudonymous relationships, but it must not be
expected to infer facts that were never supplied. Pronoun resolution and
ambiguous references need careful handling. If resolution is uncertain,
do not invent a relationship.

------------------------------------------------------------------------

# 6. Complete request lifecycle

1.  Client authenticates using a tenant-scoped API credential.
2.  Client creates a session or references an existing session.
3.  Gateway verifies tenant, user, session ownership, status and expiry.
4.  Request schema, size limits and provider configuration are
    validated.
5.  Conversation normalizer constructs the exact outbound conversation
    and relevant history.
6.  Detection engine inspects applicable text, structured fields,
    supported tool payloads and retrieved content.
7.  Policy engine evaluates entity types, confidence, tenant policy,
    purpose and destination.
8.  Session Privacy Manager looks up existing mappings or creates new
    session-scoped tokens.
9.  Sanitizer applies transformations safely using offsets or structured
    transformations. Overlapping replacements must be handled
    deterministically.
10. Final outbound inspection checks that known original values and
    prohibited sensitive values are not present.
11. Provider adapter sends only the sanitized request to Mistral or
    another explicitly configured provider.
12. Response scanner checks model output, structured output and
    supported tool arguments.
13. Gateway returns a safe response, redacts it, blocks it or returns a
    controlled error according to policy.
14. Privacy audit event records metadata and policy outcome without raw
    PII.
15. Metrics and traces record performance and outcomes without prompts,
    completions, original values, vault contents or sensitive headers.

**Fail-closed principle:** If mandatory detection, policy enforcement or
sanitization fails, the gateway must not silently forward an uninspected
request.

------------------------------------------------------------------------

# 7. Session Privacy Manager and SessionVault design

This is a foundational subsystem and should be designed before building
the provider integration.

## Responsibilities

-   Create and validate session state.
-   Resolve previously detected entities.
-   Generate stable tokens within a session.
-   Maintain pseudonymous entity metadata and relationships.
-   Prevent cross-session, cross-user and cross-tenant access.
-   Coordinate session expiry and cleanup.
-   Authorise narrowly scoped detokenization operations.
-   Support concurrency without duplicate or conflicting mappings.

## Mapping lookup scope

Every mapping lookup must be scoped by:

-   `tenant_id`
-   `session_id`
-   `entity_type`
-   Keyed fingerprint of the normalized value

Use HMAC with a secret key for duplicate detection. Do not use a plain
hash of low-entropy personal information. Keep the HMAC key separate
from the database and define key rotation.

## Vault protection

-   Use authenticated encryption such as AES-256-GCM.
-   Use unique nonces for encryption operations.
-   Store key version metadata.
-   Keep keys outside the database.
-   Prefer a managed key service in production; for the self-hosted
    deployment, use a documented local key-management approach with
    strict filesystem permissions and backups handled securely.
-   Consider envelope encryption or a documented per-tenant/per-session
    data-key strategy.
-   Restrict detokenization to explicit backend operations.
-   Audit privileged vault access without logging the original value.
-   Do not expose the vault to the LLM or ordinary dashboard users.

## Conversation history

The gateway must sanitize all relevant history before forwarding it, not
just the latest message. This includes prior user messages, assistant
messages, tool outputs and retrieved passages.

The integration contract must specify whether the client supplies
conversation history or a designated conversation service stores it. If
DPDP Shield stores history, it becomes another personal-data store with
explicit retention, access and erasure requirements.

------------------------------------------------------------------------

# 8. Functional modules

## Module A: Indian PII Detection Engine

**Purpose:** Identify structured identifiers and contextual personal
information.

Initial entity coverage:

-   Aadhaar candidates
-   PAN
-   Indian phone numbers
-   Email addresses
-   UPI IDs
-   IFSC codes
-   Bank account number candidates
-   Passport identifier candidates
-   Voter ID candidates
-   PIN codes and addresses
-   Person names
-   Dates of birth
-   Locations when relevant to policy

**Approach:**

1.  Regex and deterministic recognizers for structured formats.
2.  Context and format validation to reduce false positives.
3.  Microsoft Presidio as a baseline recognizer framework where useful.
4.  spaCy and/or transformer NER for names, locations and contextual
    entities.
5.  Hindi and Hinglish evaluation cases.
6.  Output entity type, offsets, confidence, recognizer source and
    suggested action.
7.  Keep detection separate from policy decisions.

**Deliverables:** Detection API, recognizer library, synthetic
evaluation dataset, precision/recall/F1 report and false-negative
analysis.

## Module B: Privacy Policy Engine

**Purpose:** Decide what happens after detection.

Actions:

-   `ALLOW`: permit only where policy explicitly allows.
-   `MASK`: replace with a type marker such as `[AADHAAR]`.
-   `REDACT`: remove or replace with `[REDACTED]`.
-   `TOKENIZE`: replace with a stable session-scoped pseudonym.
-   `BLOCK`: reject the request.
-   `REVIEW`: route to an authorised review path if implemented.

Policy inputs include tenant, purpose, entity type, confidence,
provider, operation and policy version. Every decision should be
traceable to the policy version used.

## Module C: Session Privacy Manager

**Purpose:** Maintain consistent pseudonyms within a session and enforce
isolation.

Responsibilities:

-   Session lifecycle.
-   Entity lookup and registration.
-   Token generation and reuse.
-   Entity metadata and pseudonymous relationships.
-   Ownership checks.
-   Expiry and cleanup.
-   Concurrency control and unique constraints.

## Module D: Secure Token Vault

**Purpose:** Store reversible mappings securely when the application
requires them.

Responsibilities:

-   Authenticated encryption.
-   Scoped lookup and detokenization.
-   Key version metadata and rotation plan.
-   Least-privilege access.
-   Erasure support.
-   Audit of privileged access.

## Module E: AI Privacy Gateway

**Purpose:** Provide one integration point for AI applications.

Responsibilities:

-   Request validation and normalization.
-   Conversation-history sanitization.
-   Policy enforcement.
-   Tokenization and masking.
-   Provider adapter routing.
-   Outbound payload inspection.
-   Response scanning.
-   Tool argument inspection for supported tools.
-   Timeouts, retries, rate limits and safe error handling.

Start with Mistral. Add other providers only after the adapter interface
and privacy tests are stable.

## Module F: Audit and Data Lineage

**Purpose:** Explain what happened without retaining sensitive content.

Safe metadata can include:

-   Request ID
-   Tenant ID
-   Protected session reference
-   Timestamp
-   Provider and model
-   Entity types detected
-   Actions applied
-   Policy ID and version
-   Outcome and error category
-   Processing latency

Never store raw prompts, raw completions, original identifiers, vault
contents, unredacted provider payloads or authorisation headers in
ordinary audit logs.

## Module G: Distributed Erasure Engine

**Purpose:** Coordinate deletion across integrated storage backends.

Workflow:

1.  Receive and authenticate the request.
2.  Verify requester or controller authority.
3.  Resolve relevant data references.
4.  Evaluate applicable retention requirements and legal holds.
5.  Create an erasure manifest and idempotent tasks.
6.  Dispatch tasks to each supported backend.
7.  Retry transient failures with bounded exponential backoff.
8.  Verify deletion or inaccessibility according to backend capability.
9.  Record completed, pending, failed or retained-with-reason outcomes.
10. Produce a report.

Initial backends: PostgreSQL, Redis, Qdrant and local object storage
when introduced.

Do not claim that deletion from DPDP Shield guarantees deletion from
third-party provider logs or backups. Assess provider-specific retention
and deletion capabilities separately.

## Module H: Privacy-aware RAG

**Purpose:** Prevent sensitive information from leaking through
ingestion and retrieval.

Workflow:

1.  Accept a document or source.
2.  Extract text using supported parsers.
3.  Detect and classify PII.
4.  Apply policy before embedding.
5.  Generate embeddings from approved sanitized content.
6.  Store vectors with tenant, owner, document and retention metadata.
7.  Enforce access control during retrieval.
8.  Scan retrieved passages before sending them to the LLM.
9.  Support document-level and subject-level deletion.

RAG is a later phase, not part of the first vertical slice.

------------------------------------------------------------------------

# 9. Complete technology stack

The stack is intentionally self-hosted. There is no AWS dependency in
the planned deployment.

## 9.1 Frontend

  Technology        Purpose
  ----------------- ----------------------------
  Next.js           Frontend framework
  TypeScript        Type safety
  Tailwind CSS      Styling
  shadcn/ui         UI components
  Recharts          Privacy analytics charts
  TanStack Query    API state and caching
  React Hook Form   Forms
  Zod               Frontend schema validation

Dashboard pages:

-   Overview
-   PII Detection
-   Live Request Metadata
-   Session Inspector
-   Privacy Policies
-   Data Lineage
-   Erasure Center
-   Provider and Storage Configuration

The session inspector should show pseudonymous entities and sanitized
conversation metadata, not original values by default.

## 9.2 Backend

  Technology     Purpose
  -------------- ---------------------------------
  Python 3.12+   Main language
  FastAPI        REST API
  Pydantic       Request and response validation
  SQLAlchemy     ORM and database access
  Alembic        Database migrations
  HTTPX          Async provider requests
  PyJWT          JWT handling where needed
  Argon2id       Password hashing
  Cryptography   Encryption primitives

Use a modular monolith. Keep modules independently testable. Extract
services only when scaling or operational needs justify it.

## 9.3 AI and NLP

  Technology                    Purpose
  ----------------------------- -----------------------------------------------------------
  Microsoft Presidio            PII recognizer framework
  spaCy                         NER and NLP pipeline
  Hugging Face Transformers     Custom or evaluated NER models
  Python regex and validators   Structured Indian identifier detection
  Mistral API                   Primary external LLM inference
  LiteLLM                       Optional provider abstraction after the first integration

**Mistral configuration:** Use Mistral as the initial provider. Select a
currently available model in configuration rather than hard-coding
assumptions throughout the codebase. `mistral-small-latest` can be used
as an initial development default if available to the account. Keep
model name configurable.

Mistral is not the primary PII detection engine. Detection, policy
enforcement and sanitization must occur before the Mistral request.

## 9.4 Storage

  -----------------------------------------------------------------------
  Technology                          Purpose
  ----------------------------------- -----------------------------------
  PostgreSQL                          Persistent relational data

  Redis                               Cache, temporary state and job
                                      broker

  Qdrant                              Vector database for later RAG

  Local filesystem/object storage     Initial document storage where
                                      needed
  -----------------------------------------------------------------------

PostgreSQL stores tenants, sessions, policies, encrypted token mappings,
audit metadata and erasure workflow records. Redis stores short-lived
state and queue data. Qdrant is introduced in the RAG and erasure
phases.

## 9.5 Security and cryptography

  Technology            Purpose
  --------------------- -------------------------------
  AES-256-GCM           Authenticated encryption
  HMAC-SHA-256          Scoped entity fingerprints
  Python Cryptography   Cryptographic implementation
  Argon2id              Password hashing
  PyJWT                 Authentication token handling

Do not reuse keys across development and production. Keep keys out of
source control and database records. Define key rotation, recovery and
secure backup procedures.

## 9.6 Background processing

  Technology   Purpose
  ------------ ---------------------------
  Celery       Background workers
  Redis        Broker and result backend
  PostgreSQL   Durable workflow state

Use Celery for erasure, cleanup and retention tasks. Tasks must be
idempotent, observable and recoverable after worker restarts.

## 9.7 Observability

  Technology      Purpose
  --------------- -----------------------------
  OpenTelemetry   Tracing and instrumentation
  Prometheus      Metrics
  Grafana         Monitoring dashboards

Do not attach raw prompts, original values, vault contents or sensitive
headers to traces. Avoid high-cardinality user and session labels in
Prometheus.

## 9.8 Testing and code quality

  Technology       Purpose
  ---------------- ------------------------------
  pytest           Unit and integration testing
  pytest-asyncio   Async tests
  Hypothesis       Property-based tests
  Locust           Load testing
  Ruff             Linting and formatting
  mypy             Static type checking

## 9.9 Infrastructure

  Technology       Purpose
  ---------------- -------------------------------------
  Docker           Containerization
  Docker Compose   Local and self-hosted orchestration
  Git and GitHub   Version control and collaboration

No AWS, S3, KMS, ECS, RDS, ElastiCache or cloud deployment dependency is
planned. If the product later needs a remote server, it can be
self-hosted with the same containerized services.

------------------------------------------------------------------------

# 10. Environment configuration

Use `.env` for local secrets and `.env.example` for safe placeholders.
Never commit `.env`.

## Initial required values for Phases 0 and 1

``` env
APP_ENV=development
DEBUG=true

SECRET_KEY=replace_with_random_secret

DATABASE_URL=postgresql+asyncpg://postgres:password@localhost:5432/dpdp_shield
REDIS_URL=redis://localhost:6379/0

VAULT_ENCRYPTION_KEY=replace_with_base64_32_byte_key
HMAC_SECRET_KEY=replace_with_random_secret
```

Generate secrets with a cryptographically secure random generator. Use a
documented encoding and validate key length when the application starts.
Do not generate production secrets at application startup.

## Add for Phase 4

``` env
MISTRAL_API_KEY=your_mistral_api_key
DEFAULT_LLM_PROVIDER=mistral
DEFAULT_LLM_MODEL=mistral-small-latest
```

The model value is a configurable development default. Confirm current
model availability in the Mistral console before use.

## Add for later phases

``` env
QDRANT_URL=http://localhost:6333
QDRANT_API_KEY=

CELERY_BROKER_URL=redis://localhost:6379/1
CELERY_RESULT_BACKEND=redis://localhost:6379/2

OTEL_ENABLED=true
OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318
LOG_LEVEL=INFO
```

Do not add unused provider keys or cloud credentials. Add configuration
only when a module needs it.

------------------------------------------------------------------------

# 11. Initial database design

Logical tables:

  Table                Responsibility
  -------------------- ------------------------------------------------
  `organizations`      Tenant records
  `api_keys`           Hashed API key metadata, scopes and revocation
  `users`              Tenant-scoped application subject references
  `privacy_sessions`   Session owner, status and expiry
  `session_entities`   Pseudonymous entity registry
  `token_vault`        Encrypted original values and key version
  `privacy_policies`   Versioned policies
  `pii_detections`     Detection metadata without plaintext values
  `audit_events`       Privacy event history
  `erasure_requests`   Erasure lifecycle
  `erasure_tasks`      Per-backend idempotent tasks

## Database requirements

-   All tenant-owned records include `tenant_id`.
-   Session-owned records include `session_id`.
-   Use composite foreign keys or equivalent constraints to prevent
    cross-tenant references.
-   Enforce uniqueness for a session entity using a scoped keyed
    fingerprint.
-   Do not store plaintext PII in detection or audit tables.
-   Store encryption key identifiers and versions, never encryption
    keys.
-   Use Alembic migrations from the beginning.
-   Consider PostgreSQL row-level security as defence in depth, not a
    substitute for application authorisation.

------------------------------------------------------------------------

# 12. API design

Initial API surface:

  -----------------------------------------------------------------------------
  Endpoint                      Method                  Purpose
  ----------------------------- ----------------------- -----------------------
  `/v1/health`                  GET                     Health check

  `/v1/sessions`                POST                    Create session

  `/v1/sessions/{session_id}`   GET                     Read session metadata

  `/v1/sessions/{session_id}`   DELETE                  Close or initiate
                                                        session erasure

  `/v1/detect`                  POST                    Detect PII

  `/v1/mask`                    POST                    Apply a masking policy

  `/v1/chat/completions`        POST                    Privacy-protected LLM
                                                        request

  `/v1/policies`                GET/POST                Read and create
                                                        policies

  `/v1/policies/{policy_id}`    PATCH                   Update policy

  `/v1/audit/events`            GET                     Query authorised audit
                                                        metadata

  `/v1/erasure`                 POST                    Create erasure request

  `/v1/erasure/{request_id}`    GET                     Read erasure status

  `/v1/metrics`                 GET                     Internal operational
                                                        metrics
  -----------------------------------------------------------------------------

Detokenization should initially be an internal, narrowly scoped
operation. Do not expose a general-purpose public detokenization
endpoint until use cases, authorisation and audit controls are defined.

Every endpoint needs documented authentication, authorisation,
validation, rate limiting, error semantics and audit behaviour.

------------------------------------------------------------------------

# 13. Repository structure

``` text
dpdp-shield/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   │   ├── sessions.py
│   │   │   ├── chat.py
│   │   │   ├── detection.py
│   │   │   ├── policies.py
│   │   │   ├── audit.py
│   │   │   └── erasure.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── security.py
│   │   │   └── encryption.py
│   │   ├── detection/
│   │   │   ├── engine.py
│   │   │   ├── recognizers/
│   │   │   ├── validators/
│   │   │   └── ner.py
│   │   ├── privacy/
│   │   │   ├── policy_engine.py
│   │   │   ├── masking.py
│   │   │   ├── tokenization.py
│   │   │   └── response_scanner.py
│   │   ├── session/
│   │   │   ├── manager.py
│   │   │   ├── entity_registry.py
│   │   │   └── isolation.py
│   │   ├── vault/
│   │   │   ├── repository.py
│   │   │   └── key_manager.py
│   │   ├── gateway/
│   │   │   ├── orchestrator.py
│   │   │   └── providers/
│   │   ├── audit/
│   │   ├── erasure/
│   │   │   ├── orchestrator.py
│   │   │   ├── workers.py
│   │   │   └── verifiers.py
│   │   ├── rag/
│   │   └── db/
│   ├── tests/
│   ├── migrations/
│   ├── Dockerfile
│   └── pyproject.toml
├── frontend/
│   ├── app/
│   ├── components/
│   ├── dashboard/
│   └── lib/
├── infrastructure/
│   ├── docker-compose.yml
│   └── monitoring/
├── docs/
│   ├── architecture.md
│   ├── api-reference.md
│   ├── security-model.md
│   └── threat-model.md
├── .env.example
├── .gitignore
└── README.md
```

------------------------------------------------------------------------

# 14. Development roadmap: all nine phases

The project has **nine phases, numbered Phase 0 through Phase 8**. The
timeline is an estimate for a solo developer working consistently. The
scope and test results, not the calendar, determine whether a phase is
complete.

## Phase 0: Architecture and threat modelling

**Objective:** Finalize the design before implementation.

Tasks:

-   Finalize product requirements and non-goals.
-   Draw architecture and data-flow diagrams.
-   Define tenant, user and session boundaries.
-   Define the request lifecycle.
-   Identify sensitive assets and trust boundaries.
-   Write the threat model.
-   Define token format, mapping scope and encryption design.
-   Define privacy policy actions and failure behaviour.
-   Define data retention and erasure states.
-   Draft database schema and API contracts.
-   Create repository and development conventions.

**Deliverables:**

-   `architecture.md`
-   `threat-model.md`
-   Initial schema diagram
-   API contract draft
-   Architecture decision records

**Exit criteria:** Trust boundaries, session ownership, vault access,
failure behaviour and data flows are documented and reviewed.

## Phase 1: Backend foundation

**Objective:** Establish a secure and reproducible application
foundation.

Technologies: Python, FastAPI, Pydantic, PostgreSQL, SQLAlchemy,
Alembic, Redis, Docker Compose.

Tasks:

-   Initialize FastAPI application.
-   Configure application settings and secret loading.
-   Configure PostgreSQL and migrations.
-   Configure Redis.
-   Create Docker Compose for local services.
-   Implement tenant-scoped API authentication.
-   Implement session creation and lookup.
-   Implement ownership and expiry checks.
-   Add health checks, structured errors and baseline tests.

**Deliverable:** A tenant can create and manage isolated sessions
through the API.

**Exit criteria:** Cross-tenant and cross-user session access is
rejected, migrations work and the local environment starts reproducibly.

## Phase 2: Indian PII Detection Engine

**Objective:** Detect structured and contextual Indian personal
information.

Technologies: Presidio, spaCy, Hugging Face Transformers, Python regex
and validators.

Tasks:

-   Implement Aadhaar candidate recognizer.
-   Implement PAN recognizer.
-   Implement phone and email recognizers.
-   Implement UPI and IFSC recognizers.
-   Add bank account, passport and voter ID candidates.
-   Add address, PIN code, person and location detection.
-   Add format and context validation.
-   Add Hindi and Hinglish test cases.
-   Return offsets, entity type, confidence and recognizer source.
-   Build a synthetic evaluation corpus.
-   Measure precision, recall, F1 and false negatives.

**Deliverable:** A documented PII detection API and reproducible
evaluation report.

**Exit criteria:** Detection quality and known limitations are measured
per entity type and language. No claim of perfect detection.

## Phase 3: Session Privacy Manager and Token Vault

**Objective:** Provide consistent pseudonymization with strict
isolation.

Technologies: PostgreSQL, Python Cryptography, AES-256-GCM and
HMAC-SHA-256.

Tasks:

-   Define session-scoped token format.
-   Implement keyed entity fingerprints.
-   Implement authenticated encryption.
-   Add key version metadata.
-   Implement session entity registry.
-   Implement token lookup and reuse.
-   Handle concurrent creation safely with transactions and unique
    constraints.
-   Enforce tenant, user and session ownership.
-   Implement expiry and cleanup.
-   Implement narrowly authorised vault lookup.
-   Add cross-session and cross-tenant security tests.

**Deliverable:** SessionVault with encrypted mappings and stable
pseudonyms within a session.

**Exit criteria:**

-   Repeated entities reuse tokens within the same session.
-   Separate sessions cannot access each other's mappings.
-   Original values are encrypted at rest.
-   No plaintext mapping appears in logs or normal API responses.
-   Expired or deleted sessions cannot retrieve mappings.

## Phase 4: AI Privacy Gateway

**Objective:** Send sanitized conversations to a real LLM provider.

Technologies: FastAPI, HTTPX, Mistral API and optional LiteLLM
abstraction.

Tasks:

-   Define provider adapter interface.
-   Integrate Mistral as the first provider.
-   Configure provider key and model through environment settings.
-   Normalize messages and conversation history.
-   Sanitize every relevant message, not just the latest.
-   Apply policy and session tokenization before provider invocation.
-   Inspect the final outbound payload.
-   Implement response scanning.
-   Inspect supported structured outputs and tool arguments.
-   Add timeouts, bounded retries and provider error handling.
-   Add mocked provider tests.

**Deliverable:** Working privacy-protected LLM API using Mistral.

**Exit criteria:**

-   Real requests work through the gateway.
-   Original test identifiers are absent from outbound payloads when
    policy requires protection.
-   Response leakage tests behave according to policy.
-   Provider errors cannot bypass inspection.
-   Provider routing is isolated behind an adapter.

## Phase 5: Privacy Policy and Audit Engine

**Objective:** Make privacy enforcement configurable and explainable.

Technologies: Pydantic, PostgreSQL, OpenTelemetry and Prometheus
instrumentation.

Tasks:

-   Implement versioned privacy policies.
-   Support allow, mask, redact, tokenize, block and review.
-   Add tenant-specific policy selection.
-   Record detection metadata and policy decisions.
-   Record provider and model destination metadata.
-   Implement audit querying with access control.
-   Add request correlation IDs.
-   Add privacy-safe metrics and traces.
-   Test that telemetry does not capture raw content.

**Deliverable:** Central policy management and privacy audit system.

**Exit criteria:** Every request has a traceable policy outcome, and
audit/telemetry contain no raw PII.

## Phase 6: Distributed Data Erasure

**Objective:** Coordinate and verify deletion across supported storage
backends.

Technologies: Celery, Redis, PostgreSQL and Qdrant when integrated.

Tasks:

-   Define erasure state machine.
-   Verify requester or controller authority.
-   Resolve subject and data-location references.
-   Evaluate retention requirements and legal holds.
-   Create erasure manifests.
-   Implement idempotent task generation.
-   Implement PostgreSQL deletion adapter.
-   Implement Redis cleanup adapter.
-   Implement Qdrant deletion adapter when vectors are present.
-   Add local object-storage adapter when document storage is
    introduced.
-   Add bounded retry and backoff.
-   Add backend-specific verification.
-   Generate erasure status and reports.
-   Test partial failures and worker restarts.

**Deliverable:** Distributed erasure orchestration with per-backend
status and verification.

**Exit criteria:** Partial failures are visible and recoverable. The
platform never reports complete deletion while required tasks remain
pending or failed.

## Phase 7: Privacy-aware RAG

**Objective:** Protect personal information during document ingestion
and retrieval.

Technologies: Qdrant, Hugging Face embedding models, document parsers
and the existing detection/policy pipeline.

Tasks:

-   Implement supported document ingestion.
-   Extract text.
-   Detect and sanitize before embedding.
-   Generate embeddings from approved sanitized content.
-   Store tenant, owner, document and retention metadata.
-   Enforce tenant and document access at retrieval.
-   Scan retrieved passages before LLM use.
-   Implement document-level and subject-level deletion.
-   Test retrieval isolation and erasure.

**Deliverable:** Privacy-aware RAG pipeline.

**Exit criteria:** Prohibited raw test PII is not embedded or sent to
the LLM, retrieval cannot cross tenant boundaries, and associated
vectors can be deleted or made inaccessible.

## Phase 8: Dashboard and production hardening

**Objective:** Deliver a complete, demonstrable self-hosted product.

Technologies: Next.js, TypeScript, Tailwind CSS, shadcn/ui, Recharts,
TanStack Query, Docker Compose, Prometheus and Grafana.

Dashboard tasks:

-   Overview and system health.
-   PII detection statistics.
-   Live request metadata.
-   Session inspector with pseudonymous entities.
-   Privacy policy management.
-   Data lineage.
-   Erasure centre.
-   Provider and storage configuration.

Hardening tasks:

-   Role-based dashboard access.
-   API authentication and authorisation review.
-   CORS and security headers.
-   Secret and key management review.
-   Dependency and container scanning.
-   Load testing.
-   Backup and recovery testing.
-   Deployment runbooks.
-   API documentation.
-   Security and privacy documentation.
-   End-to-end tests in a clean environment.

**Deliverable:** Documented, self-hosted DPDP Shield platform.

**Exit criteria:** A new developer can run the platform from the
documentation, end-to-end tests pass and known limitations are
documented.

------------------------------------------------------------------------

# 15. First vertical slice: the first end-to-end milestone

Do not start with the dashboard, RAG or every provider. First prove the
core privacy architecture with one complete flow.

**Scenario:**

1.  Create Session A.
2.  Send a synthetic message containing a name, address and identifier.
3.  Detect the entities.
4.  Generate session-scoped tokens.
5.  Store encrypted mappings.
6.  Send a sanitized prompt to Mistral.
7.  Send a second message and reuse the same tokens.
8.  Create Session B with the same synthetic person.
9.  Prove Session B cannot access Session A's mappings.
10. Attempt an unauthorised cross-session lookup and verify rejection.
11. Close or erase Session A.
12. Verify its mapping records are inaccessible and the cleanup outcome
    is recorded.

**Acceptance criteria:**

-   No original test PII in outbound provider payloads where policy
    requires masking or tokenization.
-   No original PII in ordinary logs or traces.
-   Consistent entity mapping within a session.
-   No cross-session or cross-tenant access.
-   Encrypted original mappings.
-   Verified cleanup of the session's vault records.
-   Automated tests for each criterion.

This milestone validates the product's most important architectural
assumptions.

------------------------------------------------------------------------

# 16. Testing and evaluation strategy

## Detection quality

Measure:

-   Precision
-   Recall
-   F1 score
-   False-negative rate
-   Per-entity performance
-   English versus Hindi versus Hinglish performance

Use synthetic data for development and public demonstrations. Do not use
real personal identifiers in test fixtures, screenshots or public
repositories.

## Privacy leakage tests

Test:

-   Original identifiers in outbound LLM payloads.
-   Original identifiers in logs, traces and errors.
-   PII in previous conversation turns.
-   PII in assistant messages and tool outputs.
-   PII in JSON and nested structures.
-   PII in retrieved RAG passages.
-   PII returned by the model.
-   Prompt injection attempts requesting vault contents.
-   Cross-session and cross-tenant access attempts.

## Session consistency tests

-   Same entity repeated within one session reuses the mapping.
-   Different entities receive distinct mappings.
-   Same person in separate sessions has no shared mapping access.
-   Concurrent messages do not create conflicting mappings.
-   Expired sessions cannot be used.
-   Deleted sessions cannot retrieve mappings.
-   No prior session memory is inherited unless a separate, authorised
    feature explicitly permits it.

## Erasure tests

-   Successful deletion.
-   Partial backend failure.
-   Worker crash and retry.
-   Duplicate task delivery.
-   Verification failure.
-   Retention exception or legal hold.
-   Backup and replica handling.
-   Repeated request idempotency.

## Performance tests

Measure:

-   Detection latency.
-   Sanitization latency.
-   Total gateway overhead.
-   Provider latency separately.
-   Throughput.
-   p50, p95 and p99 latency.
-   Queue delay.
-   Erasure completion time.

Initial engineering targets to validate, not assume:

-   Rule-based detection and sanitization overhead below 100 ms for
    normal-sized text requests.
-   No prohibited raw test PII in outbound requests.
-   No cross-session or cross-tenant access in the security test suite.
-   Accurate per-backend erasure outcomes.

------------------------------------------------------------------------

# 17. Security requirements

These are release-blocking requirements.

1.  Never log raw prompts, completions or original identifiers.
2.  Never send token-vault mappings to an LLM.
3.  Authenticate every API request.
4.  Authorise every session and vault operation against tenant and user
    ownership.
5.  Use TLS for network traffic outside a trusted local development
    environment.
6.  Encrypt sensitive vault data at rest using authenticated encryption.
7.  Keep keys and secrets outside source control and ordinary database
    tables.
8.  Use keyed fingerprints rather than plain hashes for sensitive-value
    matching.
9.  Apply request size limits, rate limits and abuse protection.
10. Do not let prompt content alter gateway policies or authorisation.
11. Treat provider responses, retrieved documents and tool outputs as
    untrusted input.
12. Fail closed when mandatory inspection or sanitization cannot
    complete.
13. Make deletion tasks idempotent.
14. Restrict dashboard access by role.
15. Maintain key rotation, backup and incident response procedures.

------------------------------------------------------------------------

# 18. Audit, observability and dashboard metrics

Track metadata rather than raw user content.

Suggested metrics:

-   Requests processed.
-   PII entities detected by type.
-   Policy actions by type.
-   Requests blocked.
-   Provider error rate.
-   Detection and sanitization latency.
-   Gateway overhead.
-   Response scan outcomes.
-   Erasure requests by status.
-   Deletion task retries.
-   Verification failures.
-   Storage backend health.

Use correlation IDs across gateway and workers. Do not use user IDs or
session IDs as high-cardinality Prometheus labels. Do not attach prompt
text, original values, vault contents or sensitive headers to traces.

------------------------------------------------------------------------

# 19. Self-hosted deployment plan

The project will not be deployed on AWS. Use Docker Compose for local
development and self-hosted deployment.

## Local services

-   FastAPI backend
-   PostgreSQL
-   Redis
-   Qdrant when Phase 7 begins
-   Celery worker when background tasks are introduced
-   Next.js frontend
-   Prometheus and Grafana when observability is introduced
-   Local document storage if required

Mistral remains an external API provider. Therefore, requests sent to
Mistral leave the self-hosted environment. They must be sanitized before
transmission, and provider retention and processing terms must be
assessed.

A future fully local inference option such as Ollama may be evaluated,
but it is not required for the initial project.

## Deployment practices

-   Keep `.env` out of Git.
-   Commit `.env.example` with placeholders only.
-   Separate development and production secrets.
-   Persist database and vector data in Docker volumes.
-   Restrict service ports and administrative interfaces.
-   Use TLS for remote self-hosted deployments.
-   Back up data and keys securely.
-   Test restore procedures.
-   Document upgrades and migrations.

------------------------------------------------------------------------

# 20. Risks and mitigations

  -----------------------------------------------------------------------
  Risk                                Mitigation
  ----------------------------------- -----------------------------------
  False-negative PII detection        Layered recognizers, evaluation
                                      corpus and conservative policies

  False-positive masking              Context validation and policy
                                      thresholds

  Inconsistent token mappings         Scoped uniqueness and transactional
                                      creation

  Cross-session leakage               Ownership checks, scoped queries
                                      and adversarial tests

  Vault compromise                    Authenticated encryption, least
                                      privilege and key rotation

  PII in telemetry                    Safe logging schema and automated
                                      leakage tests

  LLM reproduces sensitive data       Response scanning and controlled
                                      output policies

  Provider retains data               Provider-specific retention review
                                      and contractual controls

  Partial erasure                     Durable tasks, retries, manifests
                                      and verification

  Semantic degradation                Context-preserving pseudonyms and
                                      task-based evaluation

  High gateway latency                Efficient recognizers, bounded
                                      payloads and profiling

  RAG leakage                         Sanitization before embedding and
                                      retrieval access control
  -----------------------------------------------------------------------

------------------------------------------------------------------------

# 21. Final demonstration scenario

The final demonstration should tell one coherent story:

1.  An application creates Session A.
2.  A user sends a message containing synthetic name, address, Aadhaar
    and PAN examples.
3.  DPDP Shield detects entities and displays types and policy actions.
4.  The gateway creates session-scoped pseudonyms.
5.  Mistral receives only the sanitized prompt.
6.  A follow-up message reuses the same tokens.
7.  Session B starts with the same synthetic person but has a separate
    mapping namespace.
8.  A cross-session access attempt is rejected.
9.  A model response containing a test sensitive identifier is caught by
    the response scanner.
10. The user requests session erasure.
11. The erasure workflow processes applicable storage backends and
    verifies the outcome.
12. The dashboard displays audit metadata and the erasure manifest
    without exposing original values.

Use synthetic identifiers and clearly label all demonstration data.

------------------------------------------------------------------------

# 22. Immediate execution checklist

## Phase 0: Design

-   [ ] Finalize product requirements and non-goals.
-   [ ] Draw architecture and data-flow diagrams.
-   [ ] Write the threat model.
-   [ ] Define tenant, user and session ownership.
-   [ ] Define token and encryption design.
-   [ ] Define policy actions and failure behaviour.
-   [ ] Finalize initial schema and API contracts.

## Phase 1: Environment and backend

-   [ ] Create the repository.
-   [ ] Initialize FastAPI.
-   [ ] Configure PostgreSQL.
-   [ ] Configure Redis.
-   [ ] Create Docker Compose.
-   [ ] Add Alembic migrations.
-   [ ] Add configuration and secret handling.
-   [ ] Implement tenant authentication.
-   [ ] Implement session creation and ownership validation.

## First vertical slice

-   [ ] Detect a synthetic Indian PII candidate.
-   [ ] Apply a session-specific token.
-   [ ] Store its encrypted mapping.
-   [ ] Send a sanitized prompt to Mistral.
-   [ ] Reuse the token in a second message.
-   [ ] Start another session and prove isolation.
-   [ ] Verify no raw test PII appears in outbound payloads or logs.
-   [ ] Delete the first session mapping and verify it is inaccessible.

Do not mark the first vertical slice complete until every item passes an
automated test.

------------------------------------------------------------------------

# 23. Definition of done

DPDP Shield is ready for a serious technical demonstration when:

-   A developer can integrate the gateway through documented APIs.
-   Indian PII detection is evaluated on a reproducible synthetic
    dataset.
-   Policies can mask, redact, tokenize or block configured entities.
-   Session mappings remain consistent within a session.
-   Cross-session and cross-tenant isolation is verified.
-   Original mappings are encrypted and access-controlled.
-   Sanitized requests reach Mistral through the gateway.
-   Relevant conversation history and supported tool payloads are
    inspected.
-   Responses are scanned before returning to the application.
-   Audit records explain policy actions without storing raw PII.
-   Supported storage backends have tested deletion adapters.
-   Partial deletion failures are visible and recoverable.
-   The dashboard presents operational and privacy metadata safely.
-   The platform runs using documented self-hosted instructions.
-   Security assumptions and known limitations are documented.

------------------------------------------------------------------------

# 24. Guiding engineering principles

-   Build a modular monolith first. Avoid premature microservices.
-   Keep detection, policy decisions, tokenization and provider routing
    separate.
-   Keep original values out of ordinary application state wherever
    possible.
-   Make tenant and session boundaries explicit in every data model and
    query.
-   Prefer deterministic, testable controls over LLM-based security
    decisions.
-   Make privacy failures visible. Never silently bypass enforcement.
-   Treat logs, traces, caches, queues, embeddings and backups as
    potential data stores.
-   Measure detection quality and privacy leakage instead of relying on
    demo success.
-   Add complexity only when the previous milestone has automated tests
    and a clear reason to expand.

**Immediate priority:** Complete Phase 0, then implement Phase 1 and the
first session-scoped PII protection vertical slice. Add the remaining
modules in the documented phase order.
