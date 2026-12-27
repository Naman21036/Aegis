# DPDP Shield — Observability & Monitoring (Phase 5)

- **Prometheus (`GET /v1/metrics`):** Low-cardinality counters/histograms (`dpdp_gateway_requests_total`, `dpdp_policy_actions_total`, `dpdp_provider_errors_total`, `dpdp_multimodal_inspections_total`, `dpdp_stage_latency_seconds`). No `request_id`, `session_id`, or `user_id` labels.
- **OpenTelemetry:** Tracer `dpdp-shield.gateway` attaches safe attributes only (`dpdp.provider`, `dpdp.operation`) — never prompts, PII, vault values, or auth headers.
- **Grafana:** Baseline dashboard provided at [`infrastructure/monitoring/grafana-dashboard.json`](../infrastructure/monitoring/grafana-dashboard.json).
