"use client";

import Link from "next/link";
import { ArrowRight, Lock, Moon, Shield, Sun } from "lucide-react";
import { useTheme } from "@/components/theme-provider";

const PIPELINE = [
  { step: "01", title: "Inspect", copy: "Full conversation history, tools, and retrieved passages are scanned before anything leaves the host." },
  { step: "02", title: "Decide", copy: "Deterministic policy chooses ALLOW, MASK, REDACT, TOKENIZE, BLOCK, or REVIEW. No model votes on privacy." },
  { step: "03", title: "Seal", copy: "Session-scoped tokens replace originals. The vault keeps AES-256-GCM mappings inside the tenant boundary." },
  { step: "04", title: "Release", copy: "Only a sanitized payload reaches Mistral. The completion is scanned again before it returns." },
];

const ENTITIES = ["Aadhaar", "PAN", "Phone", "Email", "UPI", "IFSC", "Account", "Passport", "Voter ID", "PIN", "Address", "Person", "DOB", "Location"];

export default function HomePage() {
  const { theme, toggle } = useTheme();

  return (
    <div className="grain min-h-screen bg-canvas text-ink">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-6 py-6">
        <div className="flex items-center gap-3">
          <span className="grid h-10 w-10 place-items-center rounded-2xl bg-brass text-[#1c1812]">
            <Shield size={18} />
          </span>
          <div>
            <p className="font-display text-xl leading-none">DPDP Shield</p>
            <p className="kicker mt-1">Self-hosted privacy gateway</p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={toggle} className="rounded-full p-2 hairline" aria-label="Toggle theme">
            {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
          </button>
          <Link href="/dashboard/overview" className="rounded-full bg-brass px-4 py-2 text-sm font-medium text-[#1c1812]">
            Open console
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-6 pb-24">
        <section className="grid gap-12 py-16 lg:grid-cols-[1.2fr_0.8fr] lg:items-end">
          <div>
            <p className="kicker mb-4">Indian personal data · LLM boundary</p>
            <h1 className="font-display text-5xl leading-[1.05] tracking-tight md:text-7xl">
              The model sees tokens.
              <span className="block text-brass">The vault keeps the person.</span>
            </h1>
            <p className="mt-6 max-w-xl text-base leading-7 text-mute">
              DPDP Shield sits between your applications and external language models. Every request is inspected, governed, and pseudonymized on infrastructure you host. Original identifiers never travel with the prompt.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href="/dashboard/overview" className="inline-flex items-center gap-2 rounded-full bg-brass px-5 py-3 text-sm font-medium text-[#1c1812]">
                Enter operations console
                <ArrowRight size={16} />
              </Link>
              <Link href="/dashboard/detection" className="inline-flex items-center gap-2 rounded-full px-5 py-3 text-sm hairline">
                Try the detection sandbox
              </Link>
            </div>
          </div>
          <div className="rounded-[28px] bg-panel p-6 hairline">
            <p className="kicker">Fail closed</p>
            <p className="mt-3 font-display text-3xl">If inspection fails, the request stops.</p>
            <p className="mt-3 text-sm leading-6 text-mute">
              Detection, policy, vault, outbound leak checks, and response scanning are mandatory. A broken privacy step never becomes a silent bypass.
            </p>
            <div className="mt-6 grid grid-cols-2 gap-3 text-sm">
              <div className="rounded-2xl bg-raised p-4 hairline">
                <Lock size={16} className="text-brass" />
                <p className="mt-3 font-medium">AES-256-GCM vault</p>
                <p className="mt-1 text-xs text-mute">Session and tenant bound</p>
              </div>
              <div className="rounded-2xl bg-raised p-4 hairline">
                <Shield size={16} className="text-jade" />
                <p className="mt-3 font-medium">Metadata-only audit</p>
                <p className="mt-1 text-xs text-mute">No raw prompts stored</p>
              </div>
            </div>
          </div>
        </section>

        <section className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          {PIPELINE.map((item) => (
            <article key={item.step} className="rounded-[24px] bg-panel p-5 hairline">
              <p className="font-mono text-xs text-brass">{item.step}</p>
              <h2 className="mt-4 font-display text-2xl">{item.title}</h2>
              <p className="mt-3 text-sm leading-6 text-mute">{item.copy}</p>
            </article>
          ))}
        </section>

        <section className="mt-16 rounded-[28px] bg-panel p-8 hairline">
          <p className="kicker">Fourteen entity types</p>
          <h2 className="mt-3 font-display text-3xl">Built for Indian identifiers across English, Hindi, and Hinglish.</h2>
          <div className="mt-6 flex flex-wrap gap-2">
            {ENTITIES.map((entity) => (
              <span key={entity} className="rounded-full bg-raised px-3 py-1.5 text-sm hairline">
                {entity}
              </span>
            ))}
          </div>
        </section>

        <p className="mt-10 max-w-3xl text-xs leading-6 text-mute">
          DPDP Shield provides DPDP-aligned technical privacy controls. It is not a legal certification and does not guarantee compliance with the Digital Personal Data Protection Act. Masking and pseudonymization do not replace lawful basis, notices, consent, retention rules, or legal review.
        </p>
      </main>
    </div>
  );
}
