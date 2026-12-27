"use client";

import { useState } from "react";
import { Badge, Button, Input, PageHeader, Panel, outcomeTone } from "@/components/ui";
import { ERASURES, formatTime } from "@/lib/mock";
import type { ErasureRequest } from "@/lib/types";

export default function ErasurePage() {
  const [items, setItems] = useState<ErasureRequest[]>(ERASURES);
  const [selected, setSelected] = useState(ERASURES[0].id);
  const [subject, setSubject] = useState("cust_48219");
  const [confirm, setConfirm] = useState("");
  const current = items.find((item) => item.id === selected) ?? items[0];

  function createRequest() {
    if (confirm !== "ERASE") return;
    const next: ErasureRequest = {
      id: `era_${Math.random().toString(16).slice(2, 10)}`,
      scope_type: "user",
      subject_ref: subject,
      target_session_id: null,
      reason_category: "user_request",
      status: "queued",
      verification_status: "unverified",
      retention_status: "clear",
      created_at: new Date().toISOString(),
      completed_at: null,
      tasks: [
        { backend: "token_vault", status: "pending", verification_status: "unverified", attempt_count: 0, deleted_count: 0 },
        { backend: "postgresql", status: "pending", verification_status: "unverified", attempt_count: 0, deleted_count: 0 },
        { backend: "redis", status: "pending", verification_status: "unverified", attempt_count: 0, deleted_count: 0 },
        { backend: "qdrant", status: "pending", verification_status: "unverified", attempt_count: 0, deleted_count: 0 },
      ],
    };
    setItems((value) => [next, ...value]);
    setSelected(next.id);
    setConfirm("");
  }

  function retry() {
    setItems((value) =>
      value.map((item) =>
        item.id === current.id
          ? {
              ...item,
              status: "queued",
              tasks: item.tasks.map((task) =>
                task.status === "failed" ? { ...task, status: "pending", attempt_count: task.attempt_count + 1 } : task,
              ),
            }
          : item,
      ),
    );
  }

  return (
    <div>
      <PageHeader
        kicker="Govern"
        title="Distributed erasure"
        description="Erasure is tracked per backend and never marked complete while a required task is pending, failed, or unverified. External LLM logs remain outside this guarantee."
      />

      <Panel className="mb-6 p-5">
        <p className="kicker">New request</p>
        <h2 className="mb-4 font-display text-2xl">Confirm a destructive workflow</h2>
        <div className="grid gap-3 md:grid-cols-3">
          <Input value={subject} onChange={(event) => setSubject(event.target.value)} placeholder="Subject reference" />
          <Input value={confirm} onChange={(event) => setConfirm(event.target.value)} placeholder="Type ERASE to confirm" />
          <Button variant="danger" onClick={createRequest} disabled={confirm !== "ERASE"}>
            Submit erasure
          </Button>
        </div>
      </Panel>

      <div className="grid gap-4 xl:grid-cols-[0.85fr_1.15fr]">
        <Panel className="overflow-hidden">
          {items.map((item) => (
            <button
              key={item.id}
              onClick={() => setSelected(item.id)}
              className={`block w-full border-b border-line px-5 py-4 text-left ${selected === item.id ? "bg-raised" : ""}`}
            >
              <div className="flex items-center justify-between gap-3">
                <p className="font-mono text-xs">{item.id}</p>
                <Badge tone={outcomeTone(item.status)}>{item.status.replaceAll("_", " ")}</Badge>
              </div>
              <p className="mt-2 text-sm">{item.subject_ref}</p>
              <p className="mt-1 text-xs text-mute">
                {item.scope_type} · {formatTime(item.created_at)}
              </p>
            </button>
          ))}
        </Panel>

        <Panel className="p-5">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="kicker">Manifest</p>
              <h2 className="font-display text-3xl">{current.subject_ref}</h2>
              <p className="mt-2 text-sm text-mute">
                Retention: {current.retention_status.replaceAll("_", " ")} · verification {current.verification_status}
              </p>
            </div>
            <Button variant="ghost" onClick={retry}>
              Retry failed tasks
            </Button>
          </div>

          <div className="mt-6 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase tracking-wide text-mute">
                <tr className="border-y border-line">
                  <th className="py-3 font-medium">Backend</th>
                  <th className="py-3 font-medium">Status</th>
                  <th className="py-3 font-medium">Verification</th>
                  <th className="py-3 font-medium">Deleted</th>
                  <th className="py-3 font-medium">Attempts</th>
                </tr>
              </thead>
              <tbody>
                {current.tasks.map((task) => (
                  <tr key={task.backend} className="border-b border-line/70">
                    <td className="py-3 font-mono text-xs">{task.backend}</td>
                    <td className="py-3">
                      <Badge tone={outcomeTone(task.status)}>{task.status.replaceAll("_", " ")}</Badge>
                    </td>
                    <td className="py-3 text-mute">{task.verification_status}</td>
                    <td className="py-3 tabular">{task.deleted_count}</td>
                    <td className="py-3 tabular">{task.attempt_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <p className="mt-5 text-xs leading-6 text-mute">
            Erasure applies only to integrated self-hosted backends: PostgreSQL, token vault, Redis, and Qdrant. It does not guarantee deletion from external LLM provider logs or offline backups.
          </p>
        </Panel>
      </div>
    </div>
  );
}
