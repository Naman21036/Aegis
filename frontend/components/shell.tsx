"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  BookOpen,
  Boxes,
  Eraser,
  Fingerprint,
  Gauge,
  GitBranch,
  KeyRound,
  Menu,
  Moon,
  Network,
  Search,
  Settings,
  Shield,
  Sun,
  Users,
  Waypoints,
  X,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { cn } from "@/lib/cn";
import { TENANT } from "@/lib/mock";
import { useTheme } from "./theme-provider";

const NAV = [
  {
    label: "Observe",
    items: [
      { href: "/dashboard/overview", label: "Overview", icon: Gauge },
      { href: "/dashboard/gateway", label: "Gateway", icon: Waypoints },
      { href: "/dashboard/analytics", label: "Analytics", icon: Activity },
      { href: "/dashboard/lineage", label: "Lineage", icon: GitBranch },
    ],
  },
  {
    label: "Protect",
    items: [
      { href: "/dashboard/detection", label: "Detection", icon: Fingerprint },
      { href: "/dashboard/sessions", label: "Sessions", icon: KeyRound },
      { href: "/dashboard/policies", label: "Policies", icon: Shield },
      { href: "/dashboard/rag", label: "Retrieval", icon: BookOpen },
    ],
  },
  {
    label: "Govern",
    items: [
      { href: "/dashboard/erasure", label: "Erasure", icon: Eraser },
      { href: "/dashboard/providers", label: "Providers", icon: Network },
      { href: "/dashboard/infrastructure", label: "Infrastructure", icon: Boxes },
    ],
  },
  {
    label: "Operate",
    items: [
      { href: "/dashboard/team", label: "Team", icon: Users },
      { href: "/dashboard/settings", label: "Settings", icon: Settings },
    ],
  },
];

const FLAT = NAV.flatMap((group) => group.items);

export function DashboardShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { theme, toggle } = useTheme();
  const [open, setOpen] = useState(false);
  const [palette, setPalette] = useState(false);
  const [query, setQuery] = useState("");

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPalette((value) => !value);
      }
      if (event.key === "Escape") setPalette(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const matches = useMemo(
    () => FLAT.filter((item) => item.label.toLowerCase().includes(query.toLowerCase())),
    [query],
  );

  const current = FLAT.find((item) => item.href === pathname)?.label ?? "Console";

  return (
    <div className="min-h-screen bg-canvas text-ink">
      <div className="flex min-h-screen">
        <aside
          className={cn(
            "fixed inset-y-0 left-0 z-40 flex w-72 flex-col border-r border-line bg-rail p-5 transition lg:sticky lg:top-0 lg:h-screen lg:translate-x-0",
            open ? "translate-x-0" : "-translate-x-full",
          )}
        >
          <div className="mb-6 flex items-center justify-between">
            <Link href="/" className="flex items-center gap-3">
              <span className="grid h-10 w-10 place-items-center rounded-2xl bg-brass text-[#1c1812]">
                <Shield size={18} />
              </span>
              <span>
                <span className="block font-display text-xl leading-none">DPDP Shield</span>
                <span className="kicker mt-1 block">Privacy gateway</span>
              </span>
            </Link>
            <button className="lg:hidden" onClick={() => setOpen(false)} aria-label="Close navigation">
              <X size={18} />
            </button>
          </div>

          <nav className="min-h-0 flex-1 space-y-5 overflow-y-auto pr-1">
            {NAV.map((group) => (
              <div key={group.label}>
                <p className="kicker mb-2 px-2">{group.label}</p>
                <div className="space-y-1">
                  {group.items.map((item) => {
                    const active = pathname === item.href;
                    const Icon = item.icon;
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        onClick={() => setOpen(false)}
                        className={cn(
                          "flex items-center gap-3 rounded-xl px-3 py-2 text-sm transition",
                          active ? "bg-panel text-ink hairline" : "text-mute hover:bg-panel/70 hover:text-ink",
                        )}
                      >
                        <Icon size={16} />
                        {item.label}
                      </Link>
                    );
                  })}
                </div>
              </div>
            ))}
          </nav>

          <div className="mt-4 rounded-2xl bg-panel p-4 hairline">
            <p className="text-sm font-medium">{TENANT.name}</p>
            <p className="mt-1 font-mono text-[11px] text-mute">{TENANT.id}</p>
            <p className="mt-3 flex items-center gap-2 text-xs text-jade">
              <span className="h-1.5 w-1.5 rounded-full bg-jade" />
              Perimeter healthy
            </p>
          </div>
        </aside>

        {open ? <button className="fixed inset-0 z-30 bg-black/40 lg:hidden" onClick={() => setOpen(false)} aria-label="Close overlay" /> : null}

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-20 flex items-center justify-between gap-3 border-b border-line bg-canvas/90 px-4 py-3 backdrop-blur md:px-8">
            <div className="flex items-center gap-3">
              <button className="rounded-full p-2 hairline lg:hidden" onClick={() => setOpen(true)} aria-label="Open navigation">
                <Menu size={16} />
              </button>
              <div>
                <p className="kicker">Console</p>
                <p className="text-sm font-medium">{current}</p>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => setPalette(true)}
                className="hidden items-center gap-2 rounded-full px-3 py-2 text-sm text-mute hairline md:flex"
              >
                <Search size={14} />
                Jump to
                <kbd className="rounded bg-raised px-1.5 py-0.5 font-mono text-[10px]">⌘K</kbd>
              </button>
              <button onClick={toggle} className="rounded-full p-2 hairline" aria-label="Toggle theme">
                {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
              </button>
            </div>
          </header>
          <main className="flex-1 px-4 py-8 md:px-8">{children}</main>
        </div>
      </div>

      {palette ? (
        <div className="fixed inset-0 z-50 grid place-items-start bg-black/50 px-4 pt-24" onClick={() => setPalette(false)}>
          <div className="mx-auto w-full max-w-lg rounded-2xl bg-panel p-3 hairline" onClick={(event) => event.stopPropagation()}>
            <input
              autoFocus
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search console pages"
              className="focus-ring mb-2 w-full rounded-xl bg-raised px-3 py-2.5 text-sm hairline"
            />
            <div className="max-h-72 overflow-auto">
              {matches.map((item) => (
                <button
                  key={item.href}
                  className="flex w-full items-center justify-between rounded-xl px-3 py-2 text-left text-sm hover:bg-raised"
                  onClick={() => {
                    router.push(item.href);
                    setPalette(false);
                    setQuery("");
                  }}
                >
                  {item.label}
                  <span className="font-mono text-[11px] text-mute">{item.href}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
