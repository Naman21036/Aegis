"use client";

import { useMemo, useState, type ReactNode } from "react";
import { Badge, Button, PageHeader, Panel, Textarea } from "@/components/ui";
import { applyActions, detectLocal } from "@/lib/detect";

const SAMPLE = `मेरा नाम Rohan Mehta है।
Aadhaar 2345 6789 0123, PAN AAAPL1234C.
Email rohan.mehta@example.in, mobile 9988776655.
UPI rohan@oksbi, IFSC HDFC0001234, PIN 560001.`;

export default function DetectionPage() {
  const [text, setText] = useState(SAMPLE);
  const [language, setLanguage] = useState("auto");
  const [ran, setRan] = useState(true);

  const spans = useMemo(() => (ran ? detectLocal(text) : []), [ran, text]);
  const sanitized = useMemo(() => applyActions(text, spans), [text, spans]);

  const highlighted = useMemo(() => {
    if (!spans.length) return text;
    const parts: ReactNode[] = [];
    let cursor = 0;
    spans.forEach((span, index) => {
      if (span.start > cursor) parts.push(text.slice(cursor, span.start));
      parts.push(
        <mark key={`${span.start}-${index}`} className="rounded bg-brass/25 px-0.5 text-ink">
          {text.slice(span.start, span.end)}
        </mark>,
      );
      cursor = span.end;
    });
    if (cursor < text.length) parts.push(text.slice(cursor));
    return parts;
  }, [spans, text]);

  return (
    <div>
      <PageHeader
        kicker="Protect"
        title="Detection sandbox"
        description="Inspect synthetic or operator-supplied text for Indian identifiers. This local preview mirrors POST /v1/detect metadata. The live engine will replace it when the backend is connected."
        actions={
          <select
            value={language}
            onChange={(event) => setLanguage(event.target.value)}
            className="rounded-full bg-raised px-3 py-2 text-sm hairline"
          >
            <option value="auto">Language: auto</option>
            <option value="en">English</option>
            <option value="hi">Hindi</option>
            <option value="hinglish">Hinglish</option>
          </select>
        }
      />

      <div className="grid gap-4 xl:grid-cols-2">
        <Panel className="p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="font-display text-2xl">Input</h2>
            <Button onClick={() => setRan(true)}>Detect</Button>
          </div>
          <Textarea value={text} onChange={(event) => setText(event.target.value)} className="min-h-64 font-mono text-xs" />
          <p className="mt-3 text-xs text-mute">Language hint: {language}. Raw text stays in this browser session.</p>
        </Panel>
        <Panel className="p-5">
          <h2 className="mb-3 font-display text-2xl">Highlighted spans</h2>
          <div className="min-h-64 whitespace-pre-wrap rounded-xl bg-raised p-3 font-mono text-xs leading-6 hairline">{highlighted}</div>
        </Panel>
      </div>

      <Panel className="mt-6 overflow-hidden">
        <div className="px-5 py-4">
          <h2 className="font-display text-2xl">Detection metadata</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase tracking-wide text-mute">
              <tr className="border-y border-line">
                <th className="px-5 py-3 font-medium">Type</th>
                <th className="px-5 py-3 font-medium">Offsets</th>
                <th className="px-5 py-3 font-medium">Confidence</th>
                <th className="px-5 py-3 font-medium">Recognizer</th>
                <th className="px-5 py-3 font-medium">Validation</th>
                <th className="px-5 py-3 font-medium">Suggested</th>
              </tr>
            </thead>
            <tbody>
              {spans.map((span) => (
                <tr key={`${span.entity_type}-${span.start}`} className="border-b border-line/70">
                  <td className="px-5 py-3">
                    <Badge tone="brass">{span.entity_type}</Badge>
                  </td>
                  <td className="px-5 py-3 font-mono text-xs">
                    {span.start}–{span.end}
                  </td>
                  <td className="px-5 py-3 tabular">{span.confidence.toFixed(2)}</td>
                  <td className="px-5 py-3 text-mute">{span.recognizer}</td>
                  <td className="px-5 py-3 text-mute">{span.validation_status}</td>
                  <td className="px-5 py-3">{span.suggested_action}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      <Panel className="mt-6 p-5">
        <p className="kicker">Policy preview</p>
        <h2 className="mb-3 font-display text-2xl">Sanitized text</h2>
        <pre className="whitespace-pre-wrap rounded-xl bg-raised p-3 font-mono text-xs leading-6 hairline">{sanitized}</pre>
      </Panel>
    </div>
  );
}
