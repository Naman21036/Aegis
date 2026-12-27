# DPDP Shield — Request Data Lineage (Phase 5)

Each gateway request records ordered, metadata-only stages in `request_lineage`:
1. `request_received`
2. `session_validated`
3. `provider_governance_checked`
4. `pii_detection_completed`
5. `policy_evaluated`
6. `privacy_transformation_applied`
7. `outbound_inspection_completed`
8. `provider_request_initiated`
9. `provider_response_received`
10. `response_inspection_completed`
11. `final_response_returned`

Queryable per tenant via `GET /v1/audit/requests/{request_id}`. No raw prompts or sensitive values are persisted in `safe_metadata`.
