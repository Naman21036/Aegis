import { PageHeader, Panel } from "@/components/ui";

const SCOPES = [
  "sessions:read",
  "sessions:write",
  "sessions:delete",
  "pii:detect",
  "gateway:invoke",
  "policies:read",
  "policies:write",
  "audit:read",
  "providers:read",
  "providers:write",
  "erasure:read",
  "erasure:write",
];

export default function TeamPage() {
  return (
    <div>
      <PageHeader
        kicker="Operate"
        title="Team and access"
        description="The FastAPI backend authenticates tenant-scoped API keys. Operator account and RBAC administration endpoints are not exposed yet, so this page documents the current control plane."
      />

      <div className="grid gap-4 xl:grid-cols-2">
        <Panel className="p-6">
          <h2 className="font-display text-2xl">How identity works today</h2>
          <ul className="mt-4 space-y-3 text-sm leading-6 text-mute">
            <li>Callers present Authorization: Bearer dpdp_…</li>
            <li>Keys are stored only as keyed HMAC-SHA-256 digests.</li>
            <li>Tenant identity is derived from the credential. Request bodies cannot choose the tenant.</li>
            <li>The console will keep the operator key in sessionStorage when API wiring lands.</li>
          </ul>
        </Panel>
        <Panel className="p-6">
          <h2 className="font-display text-2xl">Known scopes</h2>
          <div className="mt-4 flex flex-wrap gap-2">
            {SCOPES.map((scope) => (
              <span key={scope} className="rounded-full bg-raised px-3 py-1 font-mono text-[11px] hairline">
                {scope}
              </span>
            ))}
          </div>
        </Panel>
      </div>
    </div>
  );
}
