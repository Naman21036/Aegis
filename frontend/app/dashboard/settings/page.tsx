"use client";

import { useEffect, useState } from "react";
import { Button, Input, PageHeader, Panel } from "@/components/ui";
import { useTheme } from "@/components/theme-provider";

export default function SettingsPage() {
  const { theme, toggle } = useTheme();
  const [baseUrl, setBaseUrl] = useState("http://127.0.0.1:8000");
  const [apiKey, setApiKey] = useState("");
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    setBaseUrl(sessionStorage.getItem("dpdp-api-base") ?? "http://127.0.0.1:8000");
    setApiKey(sessionStorage.getItem("dpdp-api-key") ?? "");
  }, []);

  function save() {
    sessionStorage.setItem("dpdp-api-base", baseUrl);
    sessionStorage.setItem("dpdp-api-key", apiKey);
    setSaved(true);
  }

  return (
    <div>
      <PageHeader
        kicker="Operate"
        title="Console settings"
        description="Backend wiring is intentionally deferred. These fields are stored in sessionStorage so the later connection can reuse the same operator credentials without hardcoding secrets."
      />

      <div className="grid gap-4 xl:grid-cols-2">
        <Panel className="p-6">
          <h2 className="font-display text-2xl">API connection</h2>
          <div className="mt-4 space-y-3">
            <div>
              <p className="mb-2 text-xs text-mute">Base URL</p>
              <Input value={baseUrl} onChange={(event) => setBaseUrl(event.target.value)} />
            </div>
            <div>
              <p className="mb-2 text-xs text-mute">Tenant API key</p>
              <Input type="password" value={apiKey} onChange={(event) => setApiKey(event.target.value)} placeholder="dpdp_…" />
            </div>
            <Button onClick={save}>Save for this browser session</Button>
            {saved ? <p className="text-xs text-jade">Stored locally. Live requests are not sent yet.</p> : null}
          </div>
        </Panel>

        <Panel className="p-6">
          <h2 className="font-display text-2xl">Appearance</h2>
          <p className="mt-3 text-sm text-mute">Current theme: {theme}</p>
          <Button className="mt-4" variant="ghost" onClick={toggle}>
            Switch to {theme === "dark" ? "light" : "dark"}
          </Button>
          <p className="mt-6 text-xs leading-6 text-mute">
            Demonstration telemetry is labeled throughout the console. After the API client is added, overview, gateway, sessions, policies, lineage, erasure, retrieval, providers, and health will read from `/v1`.
          </p>
        </Panel>
      </div>
    </div>
  );
}
