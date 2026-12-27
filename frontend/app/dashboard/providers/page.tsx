"use client";

import { useState } from "react";
import { Badge, Button, PageHeader, Panel } from "@/components/ui";
import { PROVIDER, formatTime } from "@/lib/mock";

export default function ProvidersPage() {
  const [acknowledged, setAcknowledged] = useState(PROVIDER.external_processing_acknowledged);
  const [verifiedAt, setVerifiedAt] = useState(PROVIDER.last_verified_at);
  const [note, setNote] = useState("No live check has been run in this frontend-only session.");

  return (
    <div>
      <PageHeader
        kicker="Govern"
        title="Provider governance"
        description="Mistral is the first adapter. Retention stays unknown until an operator records evidence. A connectivity check never proves that the provider stores nothing."
      />

      <div className="grid gap-4 xl:grid-cols-[1.1fr_0.9fr]">
        <Panel className="p-6">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="kicker">Default adapter</p>
              <h2 className="font-display text-4xl">Mistral AI</h2>
              <p className="mt-2 font-mono text-xs text-mute">{PROVIDER.default_model}</p>
            </div>
            <Badge tone={PROVIDER.enabled && PROVIDER.approved ? "jade" : "rose"}>
              {PROVIDER.enabled && PROVIDER.approved ? "approved" : "blocked"}
            </Badge>
          </div>

          <div className="mt-6 grid gap-3 sm:grid-cols-2">
            <div className="rounded-2xl bg-raised p-4 hairline">
              <p className="kicker">Retention</p>
              <p className="mt-2 text-amber">{PROVIDER.retention_status}</p>
            </div>
            <div className="rounded-2xl bg-raised p-4 hairline">
              <p className="kicker">Vision</p>
              <p className="mt-2">{PROVIDER.supports_vision ? "supported" : "disabled"}</p>
            </div>
            <div className="rounded-2xl bg-raised p-4 hairline">
              <p className="kicker">Classifications</p>
              <p className="mt-2 text-sm">{PROVIDER.supported_classifications.join(", ")}</p>
            </div>
            <div className="rounded-2xl bg-raised p-4 hairline">
              <p className="kicker">Last verified</p>
              <p className="mt-2 text-sm">{formatTime(verifiedAt)}</p>
            </div>
          </div>

          <p className="mt-6 text-sm leading-6 text-mute">{PROVIDER.retention_notes}</p>
        </Panel>

        <Panel className="p-6">
          <p className="kicker">Controls</p>
          <h2 className="font-display text-2xl">Operator acknowledgements</h2>
          <label className="mt-5 flex items-start gap-3 text-sm leading-6">
            <input
              type="checkbox"
              checked={acknowledged}
              onChange={(event) => setAcknowledged(event.target.checked)}
              className="mt-1"
            />
            External processing is acknowledged. Completions leave the self-hosted perimeter only after sanitization, and provider-side retention remains outside DPDP Shield control.
          </label>
          <Button
            className="mt-6"
            onClick={() => {
              setVerifiedAt(new Date().toISOString());
              setNote("Synthetic connectivity check recorded. This does not change retention_status from unknown.");
            }}
          >
            Run synthetic verify
          </Button>
          <p className="mt-4 text-xs leading-6 text-mute">{note}</p>
        </Panel>
      </div>
    </div>
  );
}
