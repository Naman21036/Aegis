"use client";

import Link from "next/link";
import { EntityChart, VolumeChart } from "@/components/charts";
import { Badge, PageHeader, Panel, Stat, outcomeTone } from "@/components/ui";
import { AUDIT_EVENTS, ERASURES, HEALTH, SESSIONS, formatTime, shortId } from "@/lib/mock";

export default function OverviewPage() {
  const blocked = AUDIT_EVENTS.filter((event) => event.outcome === "blocked" || event.outcome === "failed_closed").length;
  const activeSessions = SESSIONS.filter((session) => session.status === "active").length;
  const openErasure = ERASURES.filter((item) => item.status !== "completed").length;

  return (
    <div>
      <PageHeader
        kicker="Operations"
        title="The perimeter is holding."
        description="Live posture for the privacy gateway. Figures below are demonstration telemetry until the console is wired to the FastAPI backend."
      />

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <Stat label="Gateway health" value={HEALTH.status.toUpperCase()} hint="PostgreSQL, Redis, vault, Qdrant" tone="jade" />
        <Stat label="Requests today" value="635" hint="Inspected before provider egress" />
        <Stat label="Active sessions" value={String(activeSessions)} hint="Tenant-scoped pseudonym vaults" tone="brass" />
        <Stat label="Held or blocked" value={String(blocked + openErasure)} hint="Policy blocks, fail-closed, open erasure" tone="amber" />
      </div>

      <div className="mt-6 grid gap-4 xl:grid-cols-[1.3fr_0.7fr]">
        <Panel className="p-5">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <p className="kicker">Traffic</p>
              <h2 className="font-display text-2xl">Requests and blocks</h2>
            </div>
            <Badge tone="steel">24 hours</Badge>
          </div>
          <VolumeChart />
        </Panel>
        <Panel className="p-5">
          <p className="kicker">Detection mix</p>
          <h2 className="mb-4 font-display text-2xl">Entity volume</h2>
          <EntityChart />
        </Panel>
      </div>

      <div className="mt-6 grid gap-4 xl:grid-cols-[1.2fr_0.8fr]">
        <Panel className="overflow-hidden">
          <div className="flex items-center justify-between px-5 py-4">
            <h2 className="font-display text-2xl">Recent gateway events</h2>
            <Link href="/dashboard/gateway" className="text-sm text-brass">
              View all
            </Link>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase tracking-wide text-mute">
                <tr className="border-y border-line">
                  <th className="px-5 py-3 font-medium">Request</th>
                  <th className="px-5 py-3 font-medium">Outcome</th>
                  <th className="px-5 py-3 font-medium">Entities</th>
                  <th className="px-5 py-3 font-medium">Latency</th>
                  <th className="px-5 py-3 font-medium">When</th>
                </tr>
              </thead>
              <tbody>
                {AUDIT_EVENTS.slice(0, 6).map((event) => (
                  <tr key={event.id} className="border-b border-line/70">
                    <td className="px-5 py-3 font-mono text-xs">
                      <Link href={`/dashboard/lineage?request=${event.request_id}`} className="text-steel">
                        {event.request_id}
                      </Link>
                    </td>
                    <td className="px-5 py-3">
                      <Badge tone={outcomeTone(event.outcome)}>{event.outcome.replace("_", " ")}</Badge>
                    </td>
                    <td className="px-5 py-3 text-mute">
                      {Object.keys(event.entity_types_summary).join(", ") || "None"}
                    </td>
                    <td className="px-5 py-3 tabular">{event.latency_ms} ms</td>
                    <td className="px-5 py-3 text-mute">{formatTime(event.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>

        <Panel className="p-5">
          <p className="kicker">Sessions</p>
          <h2 className="mb-4 font-display text-2xl">Open vaults</h2>
          <div className="space-y-3">
            {SESSIONS.filter((session) => session.status === "active").map((session) => (
              <Link key={session.session_id} href="/dashboard/sessions" className="block rounded-2xl bg-raised p-4 hairline">
                <div className="flex items-center justify-between">
                  <p className="font-medium">{session.user_id}</p>
                  <Badge tone="jade">{session.status}</Badge>
                </div>
                <p className="mt-2 font-mono text-[11px] text-mute">{shortId(session.session_id, 18)}</p>
                <p className="mt-2 text-xs text-mute">{session.entity_count} pseudonymous entities</p>
              </Link>
            ))}
          </div>
        </Panel>
      </div>
    </div>
  );
}
