"use client";

import { useMemo, useState } from "react";
import { Badge, Button, Input, PageHeader, Panel, outcomeTone } from "@/components/ui";
import { SESSIONS, SESSION_ENTITIES, formatTime } from "@/lib/mock";
import type { PrivacySession } from "@/lib/types";

export default function SessionsPage() {
  const [sessions, setSessions] = useState<PrivacySession[]>(SESSIONS);
  const [selected, setSelected] = useState(SESSIONS[0]?.session_id ?? "");
  const [userId, setUserId] = useState("cust_new");
  const current = sessions.find((session) => session.session_id === selected) ?? sessions[0];
  const entities = current ? SESSION_ENTITIES[current.session_id] ?? [] : [];

  const activeCount = useMemo(() => sessions.filter((session) => session.status === "active").length, [sessions]);

  function createSession() {
    const id = crypto.randomUUID();
    const next: PrivacySession = {
      session_id: id,
      user_id: userId || "cust_new",
      external_session_ref: null,
      status: "active",
      policy_id: "pol_default_in",
      created_at: new Date().toISOString(),
      expires_at: new Date(Date.now() + 3600_000).toISOString(),
      closed_at: null,
      entity_count: 0,
    };
    setSessions((value) => [next, ...value]);
    setSelected(id);
  }

  function closeSession() {
    if (!current) return;
    setSessions((value) =>
      value.map((session) =>
        session.session_id === current.session_id
          ? { ...session, status: "closed", closed_at: new Date().toISOString() }
          : session,
      ),
    );
  }

  return (
    <div>
      <PageHeader
        kicker="Protect"
        title="Privacy sessions"
        description="Each session is a bounded vault. The console shows tokens, types, and counts. Original values never appear here."
        actions={<Badge tone="jade">{activeCount} active</Badge>}
      />

      <Panel className="mb-6 flex flex-col gap-3 p-5 md:flex-row md:items-end">
        <div className="flex-1">
          <p className="mb-2 text-xs text-mute">External user reference</p>
          <Input value={userId} onChange={(event) => setUserId(event.target.value)} />
        </div>
        <Button onClick={createSession}>Create session</Button>
        <Button variant="ghost" onClick={closeSession} disabled={!current || current.status !== "active"}>
          Close selected
        </Button>
      </Panel>

      <div className="grid gap-4 xl:grid-cols-[0.9fr_1.1fr]">
        <Panel className="overflow-hidden">
          <div className="px-5 py-4">
            <h2 className="font-display text-2xl">Tenant sessions</h2>
          </div>
          <div className="divide-y divide-line">
            {sessions.map((session) => (
              <button
                key={session.session_id}
                onClick={() => setSelected(session.session_id)}
                className={`block w-full px-5 py-4 text-left ${selected === session.session_id ? "bg-raised" : ""}`}
              >
                <div className="flex items-center justify-between gap-3">
                  <p className="font-medium">{session.user_id}</p>
                  <Badge tone={outcomeTone(session.status)}>{session.status}</Badge>
                </div>
                <p className="mt-1 font-mono text-[11px] text-mute">{session.session_id}</p>
                <p className="mt-2 text-xs text-mute">
                  {session.entity_count} entities · expires {formatTime(session.expires_at)}
                </p>
              </button>
            ))}
          </div>
        </Panel>

        <Panel className="p-5">
          {current ? (
            <>
              <p className="kicker">Selected session</p>
              <h2 className="font-display text-3xl">{current.user_id}</h2>
              <p className="mt-2 font-mono text-xs text-mute">{current.session_id}</p>
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <div className="rounded-2xl bg-raised p-4 hairline">
                  <p className="kicker">Status</p>
                  <p className="mt-2">{current.status}</p>
                </div>
                <div className="rounded-2xl bg-raised p-4 hairline">
                  <p className="kicker">Policy</p>
                  <p className="mt-2 font-mono text-xs">{current.policy_id}</p>
                </div>
              </div>
              <h3 className="mt-6 font-display text-2xl">Pseudonymous entities</h3>
              <p className="mt-1 text-xs text-mute">Vault plaintext is unavailable to this console.</p>
              <div className="mt-4 overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="text-xs uppercase tracking-wide text-mute">
                    <tr className="border-y border-line">
                      <th className="py-3 font-medium">Token</th>
                      <th className="py-3 font-medium">Type</th>
                      <th className="py-3 font-medium">Seen</th>
                      <th className="py-3 font-medium">Confidence</th>
                    </tr>
                  </thead>
                  <tbody>
                    {entities.length ? (
                      entities.map((entity) => (
                        <tr key={entity.token} className="border-b border-line/70">
                          <td className="py-3 font-mono text-xs text-brass">{entity.token}</td>
                          <td className="py-3">{entity.entity_type}</td>
                          <td className="py-3 tabular">{entity.occurrence_count}</td>
                          <td className="py-3 tabular">{entity.confidence.toFixed(2)}</td>
                        </tr>
                      ))
                    ) : (
                      <tr>
                        <td className="py-6 text-mute" colSpan={4}>
                          No entities recorded for this session yet.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </>
          ) : null}
        </Panel>
      </div>
    </div>
  );
}
