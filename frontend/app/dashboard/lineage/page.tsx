"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useMemo, useState } from "react";
import { Badge, Input, PageHeader, Panel, outcomeTone } from "@/components/ui";
import { AUDIT_EVENTS, LINEAGE } from "@/lib/mock";

const FALLBACK = LINEAGE.req_9f21c0aa;

function LineageInner() {
  const params = useSearchParams();
  const initial = params.get("request") ?? "req_9f21c0aa";
  const [requestId, setRequestId] = useState(initial);
  const event = AUDIT_EVENTS.find((item) => item.request_id === requestId);
  const stages = LINEAGE[requestId] ?? FALLBACK;

  const total = useMemo(() => stages.reduce((sum, stage) => sum + stage.latency_ms, 0), [stages]);

  return (
    <div>
      <PageHeader
        kicker="Observe"
        title="Request lineage"
        description="Eleven ordered stages, metadata only. Prompts, completions, and original identifiers are absent from this trace."
      />

      <Panel className="mb-6 flex flex-col gap-3 p-5 md:flex-row md:items-end">
        <div className="flex-1">
          <p className="mb-2 text-xs text-mute">Request ID</p>
          <Input value={requestId} onChange={(event) => setRequestId(event.target.value)} />
        </div>
        <div className="flex flex-wrap gap-2">
          {AUDIT_EVENTS.slice(0, 4).map((item) => (
            <button
              key={item.request_id}
              onClick={() => setRequestId(item.request_id)}
              className="rounded-full px-3 py-2 font-mono text-[11px] hairline"
            >
              {item.request_id}
            </button>
          ))}
        </div>
      </Panel>

      <div className="mb-6 grid gap-4 md:grid-cols-3">
        <Panel className="p-5">
          <p className="kicker">Outcome</p>
          <div className="mt-3">
            <Badge tone={outcomeTone(event?.outcome ?? "sanitized")}>{(event?.outcome ?? "sanitized").replace("_", " ")}</Badge>
          </div>
        </Panel>
        <Panel className="p-5">
          <p className="kicker">Policy</p>
          <p className="mt-3 font-mono text-sm">v{event?.policy_version ?? 4}</p>
        </Panel>
        <Panel className="p-5">
          <p className="kicker">Trace latency</p>
          <p className="mt-3 font-display text-3xl tabular">{total} ms</p>
        </Panel>
      </div>

      <Panel className="p-5">
        <ol className="space-y-3">
          {stages.map((stage, index) => (
            <li key={stage.stage} className="grid gap-3 rounded-2xl bg-raised p-4 hairline md:grid-cols-[48px_1fr_auto] md:items-center">
              <span className="font-mono text-xs text-brass">{String(index + 1).padStart(2, "0")}</span>
              <div>
                <p className="font-medium">{stage.stage.replaceAll("_", " ")}</p>
                <p className="mt-1 font-mono text-[11px] text-mute">
                  {Object.entries(stage.safe_metadata)
                    .map(([key, value]) => `${key}=${String(value)}`)
                    .join(" · ") || "No extra metadata"}
                </p>
              </div>
              <div className="flex items-center gap-3">
                <Badge tone={outcomeTone(stage.status)}>{stage.status}</Badge>
                <span className="tabular text-sm text-mute">{stage.latency_ms} ms</span>
              </div>
            </li>
          ))}
        </ol>
      </Panel>
    </div>
  );
}

export default function LineagePage() {
  return (
    <Suspense fallback={<p className="text-mute">Loading lineage…</p>}>
      <LineageInner />
    </Suspense>
  );
}
