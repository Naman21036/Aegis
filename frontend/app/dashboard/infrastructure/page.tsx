import { Badge, PageHeader, Panel } from "@/components/ui";
import { HEALTH } from "@/lib/mock";

const SERVICES = [
  { name: "FastAPI gateway", detail: "127.0.0.1:8000", status: HEALTH.application },
  { name: "PostgreSQL 16", detail: "tenants, vault, audit, erasure", status: HEALTH.dependencies.database },
  { name: "Redis 7", detail: "rate limits, ephemeral state, Celery", status: HEALTH.dependencies.redis },
  { name: "Qdrant", detail: "sanitized vectors", status: HEALTH.dependencies.qdrant },
  { name: "Token vault keys", detail: "AES-256-GCM + HMAC versions", status: HEALTH.dependencies.vault },
  { name: "Celery worker", detail: "erasure tasks", status: HEALTH.dependencies.celery },
];

export default function InfrastructurePage() {
  return (
    <div>
      <PageHeader
        kicker="Govern"
        title="Infrastructure"
        description="Self-hosted Compose topology. PostgreSQL, Redis, Qdrant, and workers stay on the internal bridge. Only the gateway and console bind to localhost."
      />

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {SERVICES.map((service) => (
          <Panel key={service.name} className="p-5">
            <div className="flex items-center justify-between">
              <h2 className="font-display text-2xl">{service.name}</h2>
              <Badge tone="jade">{service.status}</Badge>
            </div>
            <p className="mt-3 text-sm text-mute">{service.detail}</p>
          </Panel>
        ))}
      </div>

      <Panel className="mt-6 p-5">
        <p className="kicker">Metrics</p>
        <h2 className="mb-3 font-display text-2xl">Prometheus snippet</h2>
        <pre className="overflow-x-auto rounded-xl bg-raised p-4 font-mono text-xs leading-6 hairline">{`# HELP dpdp_gateway_requests_total Inspected gateway requests
# TYPE dpdp_gateway_requests_total counter
dpdp_gateway_requests_total{outcome="sanitized"} 512
dpdp_gateway_requests_total{outcome="blocked"} 18
dpdp_gateway_requests_total{outcome="failed_closed"} 4
# Low-cardinality labels only. No user_id, session_id, or raw PII.`}</pre>
      </Panel>
    </div>
  );
}
