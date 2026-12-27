# DPDP Shield — Erasure State Machine (Phase 6)

```mermaid
stateDiagram-v2
    [*] --> REQUESTED
    REQUESTED --> VALIDATING
    REQUESTED --> REJECTED
    VALIDATING --> REJECTED
    VALIDATING --> BLOCKED_BY_RETENTION
    VALIDATING --> MANIFEST_GENERATED
    VALIDATING --> FAILED
    BLOCKED_BY_RETENTION --> VALIDATING: hold released
    MANIFEST_GENERATED --> QUEUED
    QUEUED --> IN_PROGRESS
    IN_PROGRESS --> VERIFYING
    IN_PROGRESS --> PARTIALLY_COMPLETED
    IN_PROGRESS --> FAILED
    VERIFYING --> COMPLETED: all backends verified
    VERIFYING --> PARTIALLY_COMPLETED
    VERIFYING --> FAILED
    PARTIALLY_COMPLETED --> QUEUED: retry
    FAILED --> QUEUED: retry
    COMPLETED --> [*]
    REJECTED --> [*]
```

Every transition is validated against `ALLOWED_TRANSITIONS` and persisted immutably in `erasure_state_transitions`. A partially completed or unverified request can **never** transition to `COMPLETED`.
