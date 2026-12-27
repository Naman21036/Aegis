import { cn } from "@/lib/cn";
import type { ButtonHTMLAttributes, HTMLAttributes, InputHTMLAttributes, ReactNode, TextareaHTMLAttributes } from "react";

export function Panel({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("rounded-2xl bg-panel hairline shadow-panel", className)} {...props} />;
}

export function Button({
  className,
  variant = "primary",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" | "danger" | "quiet" }) {
  const styles = {
    primary: "bg-brass text-[#1c1812] hover:opacity-90",
    ghost: "bg-transparent text-ink hairline hover:bg-raised",
    danger: "bg-rose text-white hover:opacity-90",
    quiet: "bg-raised text-ink hover:opacity-90",
  }[variant];

  return (
    <button
      className={cn(
        "focus-ring inline-flex items-center justify-center gap-2 rounded-full px-4 py-2 text-sm font-medium transition disabled:opacity-50",
        styles,
        className,
      )}
      {...props}
    />
  );
}

export function Input({ className, ...props }: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={cn(
        "focus-ring w-full rounded-xl bg-raised px-3 py-2.5 text-sm text-ink hairline placeholder:text-mute",
        className,
      )}
      {...props}
    />
  );
}

export function Textarea({ className, ...props }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      className={cn(
        "focus-ring min-h-40 w-full rounded-xl bg-raised px-3 py-2.5 text-sm text-ink hairline placeholder:text-mute",
        className,
      )}
      {...props}
    />
  );
}

export function Badge({
  children,
  tone = "mute",
}: {
  children: ReactNode;
  tone?: "mute" | "jade" | "rose" | "amber" | "brass" | "steel";
}) {
  const tones = {
    mute: "text-mute bg-raised",
    jade: "text-jade bg-jade/10",
    rose: "text-rose bg-rose/10",
    amber: "text-amber bg-amber/10",
    brass: "text-brass bg-brass/10",
    steel: "text-steel bg-steel/10",
  }[tone];

  return (
    <span className={cn("inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-medium uppercase tracking-wide", tones)}>
      {children}
    </span>
  );
}

export function PageHeader({
  kicker,
  title,
  description,
  actions,
}: {
  kicker: string;
  title: string;
  description: string;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-8 flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
      <div className="max-w-3xl">
        <p className="kicker mb-2">{kicker}</p>
        <h1 className="font-display text-4xl leading-tight tracking-tight text-ink md:text-5xl">{title}</h1>
        <p className="mt-3 max-w-2xl text-sm leading-6 text-mute">{description}</p>
      </div>
      {actions ? <div className="flex flex-wrap gap-2">{actions}</div> : null}
    </div>
  );
}

export function Stat({
  label,
  value,
  hint,
  tone,
}: {
  label: string;
  value: string;
  hint?: string;
  tone?: "jade" | "rose" | "amber" | "brass";
}) {
  return (
    <Panel className="p-5">
      <p className="kicker">{label}</p>
      <p
        className={cn(
          "mt-3 font-display text-4xl tabular",
          tone === "jade" && "text-jade",
          tone === "rose" && "text-rose",
          tone === "amber" && "text-amber",
          tone === "brass" && "text-brass",
          !tone && "text-ink",
        )}
      >
        {value}
      </p>
      {hint ? <p className="mt-2 text-xs text-mute">{hint}</p> : null}
    </Panel>
  );
}

export function outcomeTone(outcome: string) {
  if (outcome === "sanitized" || outcome === "allowed" || outcome === "completed" || outcome === "active" || outcome === "ok" || outcome === "ready") return "jade" as const;
  if (outcome === "blocked" || outcome === "failed" || outcome === "failed_closed" || outcome === "rejected") return "rose" as const;
  if (outcome === "in_progress" || outcome === "pending" || outcome === "sanitizing" || outcome === "blocked_by_retention" || outcome === "legal_hold") return "amber" as const;
  return "mute" as const;
}
