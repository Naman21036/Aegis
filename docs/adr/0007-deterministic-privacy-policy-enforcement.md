# ADR 0007: Deterministic Privacy Policy Enforcement

- **Status:** Accepted (Phase 0)

## Context
Some AI architectures ask an LLM to judge whether a prompt contains sensitive data or whether a privacy rule should be applied. Because LLMs are probabilistic and vulnerable to prompt injection, relying on an LLM for security or policy decisions introduces unacceptable bypass risk.

## Decision
Separate **PII detection** from **policy enforcement**, and implement the **Privacy Policy Engine** as a strictly **deterministic, versioned rule engine** supporting `ALLOW`, `MASK`, `REDACT`, `TOKENIZE`, `BLOCK`, and `REVIEW`. Every decision is traceable to `(policy_id, policy_version)`. If mandatory detection, policy evaluation, or sanitization fails, the gateway **fails closed**.

## Rationale
- Prompt text, tool outputs, and retrieved documents cannot manipulate policy decisions via prompt injection.
- Deterministic rules produce reproducible, testable, and auditable outcomes.
- Explicit failure handling guarantees no silent forwarding of uninspected requests.

## Alternatives Considered
- **LLM-as-a-judge for privacy enforcement:** Rejected due to non-determinism, prompt-injection vulnerability, added latency, and sending potentially uninspected data to an external model.
- **Hard-coded masking without configurable policies:** Rejected because different tenants, purposes, and entity types require distinct actions (not every name or location must always be masked).

## Consequences
- **Positive:** Predictable enforcement, full auditability, strong prompt-injection resistance.
- **Negative:** Requires designing and maintaining versioned policy schemas and handling conservative thresholds for ambiguous entities.
