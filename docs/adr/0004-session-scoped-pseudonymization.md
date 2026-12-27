# ADR 0004: Session-Scoped Pseudonymization and SessionVault

- **Status:** Accepted (Phase 0)

## Context
Masking every personal identifier with a generic placeholder (`[PERSON]`, `[CITY]`) destroys conversational coherence when multiple people or entities appear in a dialogue. Conversely, assigning globally stable tokens derived from raw PII enables cross-session tracking and re-identification attacks.

## Decision
Adopt **session-scoped pseudonymization** backed by a dedicated **SessionVault**. Within one bounded `(tenant_id, session_id)`, repeated entities reuse consistent pseudonymous tokens (e.g., `PERSON_001`, `CITY_001`). Separate sessions maintain separate mapping namespaces and separate encrypted records. Original values are stored encrypted in `token_vault` and are never exposed to external LLMs or ordinary dashboard views.

## Rationale
- Preserves conversational context and entity relationships for LLM tasks without routinely exposing raw identifiers.
- Limits the blast radius of a compromised token or prompt to a single bounded session.
- Clearly distinguishes **pseudonymization** (reversible inside an authorized backend scope) from irreversible **anonymization**.

## Alternatives Considered
- **Stateless generic masking only:** Rejected as the sole mode because it breaks multi-entity conversation tracking (remains available as the `MASK` policy action).
- **Global cross-session tokens:** Rejected because they create a global correlatable identifier equivalent to new PII.

## Consequences
- **Positive:** Strong isolation, clean expiry/erasure boundary, useful context preservation.
- **Negative:** Adds stateful storage (`session_entities` + `token_vault`), concurrency handling, and encryption/key-management obligations.
