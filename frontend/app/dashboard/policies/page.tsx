"use client";

import { useState } from "react";
import { Badge, Button, PageHeader, Panel } from "@/components/ui";
import { POLICIES } from "@/lib/mock";
import type { PrivacyPolicy } from "@/lib/types";

export default function PoliciesPage() {
  const [policies, setPolicies] = useState<PrivacyPolicy[]>(POLICIES);
  const [selected, setSelected] = useState(POLICIES[0].policy_id);
  const current = policies.find((policy) => policy.policy_id === selected) ?? policies[0];

  function toggle(policy: PrivacyPolicy) {
    setPolicies((value) =>
      value.map((item) => {
        if (item.policy_id === policy.policy_id) {
          return { ...item, status: item.status === "active" ? "inactive" : "active", version: item.version + 1 };
        }
        if (policy.status === "inactive") return { ...item, status: "inactive" };
        return item;
      }),
    );
  }

  return (
    <div>
      <PageHeader
        kicker="Protect"
        title="Privacy policies"
        description="Rules are versioned and deterministic. Prompt text cannot rewrite a policy. Highest priority wins; ties break toward the more restrictive action."
      />

      <div className="grid gap-4 xl:grid-cols-[0.8fr_1.2fr]">
        <Panel className="overflow-hidden">
          {policies.map((policy) => (
            <button
              key={policy.policy_id}
              onClick={() => setSelected(policy.policy_id)}
              className={`block w-full border-b border-line px-5 py-4 text-left ${selected === policy.policy_id ? "bg-raised" : ""}`}
            >
              <div className="flex items-center justify-between gap-3">
                <p className="font-medium">{policy.name}</p>
                <Badge tone={policy.status === "active" ? "jade" : "mute"}>{policy.status}</Badge>
              </div>
              <p className="mt-2 text-xs text-mute">
                Version {policy.version} · default {policy.default_action}
              </p>
            </button>
          ))}
        </Panel>

        <Panel className="p-5">
          <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
            <div>
              <p className="kicker">Selected policy</p>
              <h2 className="font-display text-3xl">{current.name}</h2>
              <p className="mt-2 text-sm text-mute">
                Last published by {current.actor}. Historical versions remain attached to audit records.
              </p>
            </div>
            <Button variant={current.status === "active" ? "ghost" : "primary"} onClick={() => toggle(current)}>
              {current.status === "active" ? "Deactivate" : "Activate"}
            </Button>
          </div>

          <div className="mt-6 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase tracking-wide text-mute">
                <tr className="border-y border-line">
                  <th className="py-3 font-medium">Entity</th>
                  <th className="py-3 font-medium">Min confidence</th>
                  <th className="py-3 font-medium">Action</th>
                  <th className="py-3 font-medium">Priority</th>
                </tr>
              </thead>
              <tbody>
                {current.rules.map((rule, index) => (
                  <tr key={`${rule.entity_type}-${index}`} className="border-b border-line/70">
                    <td className="py-3 font-mono text-xs">{rule.entity_type}</td>
                    <td className="py-3 tabular">{rule.min_confidence.toFixed(2)}</td>
                    <td className="py-3">
                      <Badge tone={rule.action === "BLOCK" ? "rose" : rule.action === "REVIEW" ? "amber" : "brass"}>{rule.action}</Badge>
                    </td>
                    <td className="py-3 tabular">{rule.priority}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      </div>
    </div>
  );
}
