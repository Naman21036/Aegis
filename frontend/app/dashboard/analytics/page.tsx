"use client";

import { LatencyChart, VolumeChart } from "@/components/charts";
import { PageHeader, Panel, Stat } from "@/components/ui";
import { AUDIT_EVENTS } from "@/lib/mock";

export default function AnalyticsPage() {
  const latencies = AUDIT_EVENTS.map((event) => event.latency_ms).sort((a, b) => a - b);
  const p50 = latencies[Math.floor(latencies.length * 0.5)] ?? 0;
  const p95 = latencies[Math.floor(latencies.length * 0.95)] ?? latencies[latencies.length - 1] ?? 0;
  const sanitized = AUDIT_EVENTS.filter((event) => event.outcome === "sanitized").length;

  return (
    <div>
      <PageHeader
        kicker="Observe"
        title="Latency and outcomes"
        description="Operational analytics derived from privacy-safe audit metadata. Raw prompts and original identifiers never enter these charts."
      />

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <Stat label="Sample p50" value={`${p50} ms`} hint="From current demonstration events" />
        <Stat label="Sample p95" value={`${p95} ms`} hint="Includes provider round trip" tone="brass" />
        <Stat label="Sanitized share" value={`${Math.round((sanitized / AUDIT_EVENTS.length) * 100)}%`} hint="Transformed before egress" tone="jade" />
        <Stat label="Fail closed" value={String(AUDIT_EVENTS.filter((event) => event.outcome === "failed_closed").length)} hint="Inspection halted the request" tone="rose" />
      </div>

      <div className="mt-6 grid gap-4 xl:grid-cols-2">
        <Panel className="p-5">
          <p className="kicker">Volume</p>
          <h2 className="mb-4 font-display text-2xl">Hourly request load</h2>
          <VolumeChart />
        </Panel>
        <Panel className="p-5">
          <p className="kicker">Pipeline</p>
          <h2 className="mb-4 font-display text-2xl">Stage latency</h2>
          <LatencyChart />
          <p className="mt-3 text-xs text-mute">Detect, policy, provider, and response scan stacked by percentile.</p>
        </Panel>
      </div>

      <Panel className="mt-6 overflow-hidden">
        <div className="px-5 py-4">
          <h2 className="font-display text-2xl">Outcome ledger</h2>
        </div>
        <table className="w-full text-left text-sm">
          <thead className="text-xs uppercase tracking-wide text-mute">
            <tr className="border-y border-line">
              <th className="px-5 py-3 font-medium">Outcome</th>
              <th className="px-5 py-3 font-medium">Count</th>
              <th className="px-5 py-3 font-medium">Meaning</th>
            </tr>
          </thead>
          <tbody>
            {[
              ["sanitized", "PII transformed, provider contacted, response scanned"],
              ["allowed", "No actionable entities after policy evaluation"],
              ["blocked", "Policy or session state refused egress"],
              ["failed_closed", "Mandatory inspection failed; provider never contacted"],
            ].map(([outcome, meaning]) => (
              <tr key={outcome} className="border-b border-line/70">
                <td className="px-5 py-3 font-medium">{outcome.replace("_", " ")}</td>
                <td className="px-5 py-3 tabular">{AUDIT_EVENTS.filter((event) => event.outcome === outcome).length}</td>
                <td className="px-5 py-3 text-mute">{meaning}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>
    </div>
  );
}
