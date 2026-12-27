"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { Badge, Button, Input, PageHeader, Panel, Textarea, outcomeTone } from "@/components/ui";
import { applyActions, detectLocal } from "@/lib/detect";
import { AUDIT_EVENTS, formatTime } from "@/lib/mock";

const SAMPLE = `Customer name: Ananya Sharma
Please confirm the refund for PAN ABCDE1234F.
UPI: ananya@okaxis
Phone +91 9876543210`;

export default function GatewayPage() {
  const [query, setQuery] = useState("");
  const [prompt, setPrompt] = useState(SAMPLE);
  const [ran, setRan] = useState(false);

  const filtered = useMemo(
    () =>
      AUDIT_EVENTS.filter((event) =>
        [event.request_id, event.session_id, event.outcome, event.model].join(" ").toLowerCase().includes(query.toLowerCase()),
      ),
    [query],
  );

  const spans = detectLocal(prompt);
  const sanitized = applyActions(prompt, spans);

  return (
    <div>
      <PageHeader
        kicker="Observe"
        title="Gateway traffic"
        description="Every completion is inspected across the full history, transformed by policy, and released only after an outbound leak check. Demonstration data is shown until the API is connected."
      />

      <Panel className="mb-6 p-5">
        <div className="mb-4 flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
          <div>
            <p className="kicker">Playground</p>
            <h2 className="font-display text-2xl">Sanitize before egress</h2>
          </div>
          <Button onClick={() => setRan(true)}>Run local pipeline</Button>
        </div>
        <div className="grid gap-4 lg:grid-cols-2">
          <div>
            <p className="mb-2 text-xs text-mute">Inbound conversation excerpt</p>
            <Textarea value={prompt} onChange={(event) => setPrompt(event.target.value)} />
          </div>
          <div>
            <p className="mb-2 text-xs text-mute">Sanitized payload that would leave the host</p>
            <pre className="min-h-40 whitespace-pre-wrap rounded-xl bg-raised p-3 font-mono text-xs leading-6 hairline">
              {ran ? sanitized : "Run the pipeline to preview tokenization and masking."}
            </pre>
          </div>
        </div>
        {ran ? (
          <p className="mt-3 text-xs text-mute">
            {spans.length} entities handled. Provider contact is simulated in this frontend-only build.
          </p>
        ) : null}
      </Panel>

      <Panel className="overflow-hidden">
        <div className="flex flex-col gap-3 px-5 py-4 md:flex-row md:items-center md:justify-between">
          <h2 className="font-display text-2xl">Request log</h2>
          <Input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search request, session, outcome" className="md:max-w-xs" />
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase tracking-wide text-mute">
              <tr className="border-y border-line">
                <th className="px-5 py-3 font-medium">Request</th>
                <th className="px-5 py-3 font-medium">Session</th>
                <th className="px-5 py-3 font-medium">Outcome</th>
                <th className="px-5 py-3 font-medium">Actions</th>
                <th className="px-5 py-3 font-medium">Latency</th>
                <th className="px-5 py-3 font-medium">When</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((event) => (
                <tr key={event.id} className="border-b border-line/70">
                  <td className="px-5 py-3 font-mono text-xs">
                    <Link href={`/dashboard/lineage?request=${event.request_id}`} className="text-steel">
                      {event.request_id}
                    </Link>
                  </td>
                  <td className="px-5 py-3 font-mono text-[11px] text-mute">{event.session_id?.slice(0, 8)}</td>
                  <td className="px-5 py-3">
                    <Badge tone={outcomeTone(event.outcome)}>{event.outcome.replace("_", " ")}</Badge>
                  </td>
                  <td className="px-5 py-3 text-mute">
                    {Object.entries(event.actions_summary)
                      .map(([action, count]) => `${action} ${count}`)
                      .join(" · ") || "—"}
                  </td>
                  <td className="px-5 py-3 tabular">{event.latency_ms} ms</td>
                  <td className="px-5 py-3 text-mute">{formatTime(event.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
