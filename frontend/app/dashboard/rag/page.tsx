"use client";

import { useState } from "react";
import { Badge, Button, Input, PageHeader, Panel, Textarea, outcomeTone } from "@/components/ui";
import { RAG_DOCS, formatTime } from "@/lib/mock";
import type { RagDocument } from "@/lib/types";

export default function RagPage() {
  const [docs, setDocs] = useState<RagDocument[]>(RAG_DOCS);
  const [title, setTitle] = useState("Collections FAQ");
  const [query, setQuery] = useState("How should a merchant handle a failed UPI collect?");
  const [hits, setHits] = useState<string[]>([]);

  function ingest() {
    const next: RagDocument = {
      id: `doc_${Math.random().toString(16).slice(2, 8)}`,
      owner_user_ref: "ops_console",
      title,
      safe_filename: `${title.toLowerCase().replaceAll(" ", "-")}.md`,
      mime_type: "text/markdown",
      classification: "internal",
      status: "ready",
      current_version: 1,
      entities_masked: 4,
      created_at: new Date().toISOString(),
    };
    setDocs((value) => [next, ...value]);
  }

  function search() {
    setHits([
      "Sanitized passage · merchant-onboarding-playbook.pdf · score 0.82 · PERSON_014 and PHONE_003 already tokenized",
      "Sanitized passage · upi-dispute-notes.md · score 0.77 · no residual structured identifiers",
    ]);
  }

  return (
    <div>
      <PageHeader
        kicker="Protect"
        title="Privacy-aware retrieval"
        description="Documents are sanitized before embedding. Search is ACL-gated by owner, and retrieved passages are scanned again before they can enter a prompt."
      />

      <div className="grid gap-4 xl:grid-cols-2">
        <Panel className="p-5">
          <h2 className="font-display text-2xl">Ingest</h2>
          <p className="mt-2 text-sm text-mute">Upload is simulated here. The live path posts base64 content to /v1/rag/documents after local sanitization.</p>
          <div className="mt-4 space-y-3">
            <Input value={title} onChange={(event) => setTitle(event.target.value)} />
            <Button onClick={ingest}>Sanitize and index</Button>
          </div>
        </Panel>
        <Panel className="p-5">
          <h2 className="font-display text-2xl">Search</h2>
          <Textarea value={query} onChange={(event) => setQuery(event.target.value)} className="mt-4 min-h-24" />
          <Button className="mt-3" variant="quiet" onClick={search}>
            Retrieve sanitized passages
          </Button>
          <div className="mt-4 space-y-2">
            {hits.map((hit) => (
              <p key={hit} className="rounded-xl bg-raised p-3 text-sm hairline">
                {hit}
              </p>
            ))}
          </div>
        </Panel>
      </div>

      <Panel className="mt-6 overflow-hidden">
        <div className="px-5 py-4">
          <h2 className="font-display text-2xl">Indexed documents</h2>
        </div>
        <table className="w-full text-left text-sm">
          <thead className="text-xs uppercase tracking-wide text-mute">
            <tr className="border-y border-line">
              <th className="px-5 py-3 font-medium">Title</th>
              <th className="px-5 py-3 font-medium">Owner</th>
              <th className="px-5 py-3 font-medium">Class</th>
              <th className="px-5 py-3 font-medium">Status</th>
              <th className="px-5 py-3 font-medium">Masked</th>
              <th className="px-5 py-3 font-medium">Indexed</th>
            </tr>
          </thead>
          <tbody>
            {docs.map((doc) => (
              <tr key={doc.id} className="border-b border-line/70">
                <td className="px-5 py-3">
                  <p>{doc.title}</p>
                  <p className="font-mono text-[11px] text-mute">{doc.safe_filename}</p>
                </td>
                <td className="px-5 py-3 text-mute">{doc.owner_user_ref}</td>
                <td className="px-5 py-3">{doc.classification}</td>
                <td className="px-5 py-3">
                  <Badge tone={outcomeTone(doc.status)}>{doc.status}</Badge>
                </td>
                <td className="px-5 py-3 tabular">{doc.entities_masked}</td>
                <td className="px-5 py-3 text-mute">{formatTime(doc.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>
    </div>
  );
}
