# ADR 0008: Full Conversation History Inspection

- **Status:** Accepted (Phase 0)

## Context
LLM applications typically send multi-turn conversation histories containing prior user messages, assistant replies, tool outputs, and retrieved passages on each request. Inspecting only the latest user message leaves a trivial leakage path for sensitive data introduced earlier in the thread or echoed by tools/models.

## Decision
Normalize and inspect the **entire outbound conversation payload** on every gateway request—including prior user messages, assistant messages, supported tool arguments/outputs, and retrieved RAG passages—before executing the final outbound check and calling Mistral. By default, the integrating client supplies conversation history and DPDP Shield processes it in memory without persisting raw prompt text.

## Rationale
- Closes multi-turn, assistant-echo, and indirect tool/RAG leakage vectors.
- Keeps raw conversation text out of DPDP Shield's persistent storage unless a future feature explicitly adds encrypted history storage with retention and erasure controls.
- Ensures consistent session-scoped token reuse across the entire conversation sent to the LLM.

## Alternatives Considered
- **Inspect latest user message only:** Rejected as an unacceptable privacy bypass vector.
- **Persist all raw conversation history inside DPDP Shield by default:** Rejected because it creates an unnecessary high-risk personal-data store.

## Consequences
- **Positive:** Comprehensive egress protection across all turns and tool payloads; minimal persistent raw PII footprint.
- **Negative:** Higher CPU/latency cost on long histories, mitigated by bounded payload limits, efficient recognizers, and latency profiling.
