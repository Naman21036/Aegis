# ADR 0006: Mistral AI as Initial LLM Provider

- **Status:** Accepted (Phase 0)

## Context
DPDP Shield needs a real external LLM provider to validate its privacy gateway pipeline, sanitization, outbound inspection, and response scanning in Phase 4 and the first vertical slice. However, provider-specific logic must not leak across the core privacy engine.

## Decision
Use **Mistral AI** (`DEFAULT_LLM_PROVIDER=mistral`) as the initial external LLM provider behind a strict **provider adapter interface** (`gateway/providers/`). Keep the model name configurable (`DEFAULT_LLM_MODEL`, with `mistral-small-latest` as an initial development default if available).

## Rationale
- Establishes a concrete, working integration quickly without coupling the architecture to a single vendor.
- Adapter isolation enables adding other providers (or optional LiteLLM / future local Ollama evaluation) later once privacy tests are stable.
- Clearly keeps Mistral **outside** the trust boundary: Mistral is never used as the primary PII detector or policy engine.

## Alternatives Considered
- **Multi-provider matrix from day one:** Rejected because it slows validation of the core privacy pipeline before tests are stable.
- **Local-only LLM (e.g., Ollama) as initial requirement:** Rejected for initial release due to hardware constraints; kept as a potential future evaluation.

## Consequences
- **Positive:** Focused vertical slice, configurable model selection, clean vendor boundary.
- **Negative:** Outbound sanitized payloads leave the self-hosted perimeter; DPDP Shield cannot guarantee deletion inside Mistral's logs or backups, so contractual/DPA review is required.
