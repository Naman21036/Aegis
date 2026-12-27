# DPDP Shield — Retention Policies & Legal Holds (Phase 6)

- **`retention_policies`:** Tenant-scoped minimum retention window (`min_retention_seconds`) per `scope_type`.
- **`legal_holds`:** Active holds bound to `subject_ref` or `session_id` with `reason_category`, `created_by`, and audit timestamps.
- Enforcement: `evaluate_retention_and_holds()` runs **before** discovery/deletion. Any active hold transitions the request to `BLOCKED_BY_RETENTION` and never deletes held data.
- Releasing a hold (`release_legal_hold`) requires authorized actor attribution and allows a subsequent erasure request to proceed cleanly.
- Legal disclaimer: retention windows and hold eligibility require organisation-specific legal configuration.
