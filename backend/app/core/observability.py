"""Low-cardinality Prometheus metrics and privacy-safe OpenTelemetry tracing."""

from __future__ import annotations

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import Counter, Histogram

# Initialize OpenTelemetry tracer provider without attaching raw content to spans
_tracer_provider = TracerProvider()
if not isinstance(trace.get_tracer_provider(), TracerProvider):
    trace.set_tracer_provider(_tracer_provider)

tracer = trace.get_tracer("dpdp-shield.gateway")

# Low-cardinality Prometheus metrics (NO request_id, session_id, or user_id labels)
GATEWAY_REQUESTS_TOTAL = Counter(
    "dpdp_gateway_requests_total",
    "Total AI Privacy Gateway requests processed.",
    ["outcome", "provider"],
)
POLICY_ACTIONS_TOTAL = Counter(
    "dpdp_policy_actions_total",
    "Distribution of deterministic privacy policy actions applied.",
    ["action"],
)
PROVIDER_ERRORS_TOTAL = Counter(
    "dpdp_provider_errors_total",
    "External LLM provider errors by safe category.",
    ["provider", "category"],
)
MULTIMODAL_INSPECTIONS_TOTAL = Counter(
    "dpdp_multimodal_inspections_total",
    "Multimodal media inspection outcomes.",
    ["modality", "outcome"],
)
STAGE_LATENCY_SECONDS = Histogram(
    "dpdp_stage_latency_seconds",
    "Processing latency by gateway stage.",
    ["stage"],
    buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)
