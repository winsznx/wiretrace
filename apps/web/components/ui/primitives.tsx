"use client";

import { AlertCircle, Check, CircleDashed, Copy, HelpCircle, Minus, X } from "lucide-react";
import Link from "next/link";
import { useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import type { Tone } from "@/lib/format";
import type { ApiError } from "@/lib/api";

const toneChip: Record<Tone, string> = {
  pass: "bg-pass-soft text-pass",
  fail: "bg-fail-soft text-fail",
  warn: "bg-warn-soft text-warn",
  muted: "bg-surface-sunken text-text-2",
  ref: "bg-ref-soft text-ref",
  kiro: "bg-kiro-soft text-kiro",
};
const toneIcon: Record<Tone, ReactNode> = {
  pass: <Check size={12} strokeWidth={3} />,
  fail: <X size={12} strokeWidth={3} />,
  warn: <HelpCircle size={12} strokeWidth={2.5} />,
  muted: <Minus size={12} strokeWidth={3} />,
  ref: <CircleDashed size={12} strokeWidth={2.5} />,
  kiro: <CircleDashed size={12} strokeWidth={2.5} />,
};

/** Status always pairs color with a word and an icon, never color alone. */
export function Status({ tone, children, title }: { tone: Tone; children: ReactNode; title?: string }) {
  return (
    <span title={title} className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[12.5px] font-medium ${toneChip[tone]}`}>
      <span aria-hidden>{toneIcon[tone]}</span>
      {children}
    </span>
  );
}

/** Small pill label above a heading. */
export function Chip({ children, icon }: { children: ReactNode; icon?: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-2 rounded-full border border-line bg-surface px-3.5 py-1.5 text-[13px] text-text-2 shadow-card">
      {icon ? <span aria-hidden className="text-kiro">{icon}</span> : null}
      {children}
    </span>
  );
}

type Variant = "primary" | "secondary" | "ghost" | "danger";
const variants: Record<Variant, string> = {
  primary: "bg-primary text-primary-fg hover:opacity-90 font-medium",
  secondary: "border border-line-strong bg-surface text-text hover:bg-surface-muted font-medium",
  ghost: "text-text-2 hover:text-text hover:bg-surface-sunken",
  danger: "border border-fail/40 bg-surface text-fail hover:bg-fail-soft font-medium",
};
type Size = "sm" | "md" | "lg";
const sizes: Record<Size, string> = { sm: "h-8 px-3 text-[13px]", md: "h-10 px-4 text-sm", lg: "h-12 px-6 text-[15px]" };

export function Button({ variant = "secondary", size = "md", busy, children, className = "", ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: Size; busy?: boolean }) {
  return (
    <button
      {...rest}
      disabled={rest.disabled || busy}
      aria-busy={busy || undefined}
      className={`inline-flex items-center justify-center gap-2 rounded-full transition disabled:cursor-not-allowed disabled:opacity-45 ${sizes[size]} ${variants[variant]} ${className}`}
    >
      {busy ? <span aria-hidden className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent" /> : null}
      {children}
    </button>
  );
}

export function LinkButton({ href, variant = "secondary", size = "md", children, className = "" }: { href: string; variant?: Variant; size?: Size; children: ReactNode; className?: string }) {
  const cls = `inline-flex items-center justify-center gap-2 rounded-full transition ${sizes[size]} ${variants[variant]} ${className}`;
  if (href.startsWith("http")) {
    return (
      <a href={href} className={cls} rel="noopener noreferrer" target="_blank">
        {children}
      </a>
    );
  }
  if (href.startsWith("/api/")) {
    return (
      <a href={href} className={cls}>
        {children}
      </a>
    );
  }
  return (
    <Link href={href} className={cls}>
      {children}
    </Link>
  );
}

export function Panel({ children, className = "", title, actions, description, flush }: { children: ReactNode; className?: string; title?: ReactNode; actions?: ReactNode; description?: ReactNode; flush?: boolean }) {
  return (
    <section className={`rounded-[var(--radius-panel)] border border-line bg-surface shadow-card ${className}`}>
      {title ? (
        <header className="flex flex-wrap items-start justify-between gap-3 px-5 pb-1 pt-4">
          <div className="min-w-0">
            <h2 className="text-[15px] font-semibold tracking-tight">{title}</h2>
            {description ? <p className="mt-0.5 text-[13px] text-text-2">{description}</p> : null}
          </div>
          {actions ? <div className="flex items-center gap-2">{actions}</div> : null}
        </header>
      ) : null}
      <div className={flush ? "" : "px-5 pb-5 pt-3"}>{children}</div>
    </section>
  );
}

export function PageHeader({ title, description, actions }: { title: ReactNode; description?: ReactNode; actions?: ReactNode; crumbs?: { href: string; label: string }[] }) {
  return (
    <div className="mb-7 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        <h1 className="text-[28px] font-semibold leading-tight tracking-[-0.025em]">{title}</h1>
        {description ? <div className="mt-1.5 max-w-[70ch] text-[15px] text-text-2">{description}</div> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}

export function Empty({ children, action, title }: { children: ReactNode; action?: ReactNode; title?: string }) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-[var(--radius-panel)] border border-dashed border-line-strong bg-surface-muted px-6 py-12 text-center">
      {title ? <p className="text-[17px] font-semibold tracking-tight">{title}</p> : null}
      <p className="max-w-[52ch] text-[14px] text-text-2">{children}</p>
      {action ? <div className="mt-1">{action}</div> : null}
    </div>
  );
}

export function Loading({ label }: { label: string }) {
  return (
    <div role="status" aria-live="polite" className="space-y-2.5 py-2">
      <span className="sr-only">{label}</span>
      <p aria-hidden className="text-[13px] text-muted">{label}</p>
      <div aria-hidden className="h-3 w-2/3 animate-pulse rounded-full bg-surface-sunken" />
      <div aria-hidden className="h-3 w-1/2 animate-pulse rounded-full bg-surface-sunken" />
      <div aria-hidden className="h-3 w-3/5 animate-pulse rounded-full bg-surface-sunken" />
    </div>
  );
}

export function ErrorNote({ error, title, retry }: { error: unknown; title?: string; retry?: () => void }) {
  const e = error as ApiError | undefined;
  const status = e?.problem?.status;
  const message =
    status === 403 ? "You do not have access to this." : status === 404 ? "This could not be found." : e?.problem?.detail || (error instanceof Error ? error.message : "Something went wrong.");
  return (
    <div role="alert" className="flex gap-3 rounded-[var(--radius-panel)] border border-fail/25 bg-fail-soft px-4 py-3 text-sm">
      <AlertCircle size={18} className="mt-0.5 shrink-0 text-fail" aria-hidden />
      <div className="min-w-0">
        <p className="font-medium text-fail">{title ?? e?.problem?.title ?? "Something went wrong"}</p>
        <p className="mt-0.5 text-text">{message}</p>
        {e?.problem?.field_errors?.length ? (
          <ul className="mt-1 list-disc pl-5">
            {e.problem.field_errors.map((f) => (
              <li key={f.path + f.message}>
                <code className="font-mono text-[12px]">{f.path}</code>: {f.message}
              </li>
            ))}
          </ul>
        ) : null}
        <div className="mt-2 flex items-center gap-3">
          {retry ? (
            <button onClick={retry} className="text-sm font-medium text-text underline underline-offset-2">
              Retry
            </button>
          ) : null}
          {e?.problem?.request_id ? <span className="font-mono text-[11.5px] text-muted">reference {e.problem.request_id.slice(0, 8)}</span> : null}
        </div>
      </div>
    </div>
  );
}

export function CopyText({ value, label, display }: { value: string; label: string; display?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      onClick={async () => {
        await navigator.clipboard.writeText(value);
        setCopied(true);
        setTimeout(() => setCopied(false), 1500);
      }}
      className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface px-2.5 py-0.5 font-mono text-[12px] text-text-2 hover:text-text"
      aria-label={`Copy ${label}`}
    >
      {display ?? value}
      {copied ? <Check size={12} aria-hidden /> : <Copy size={12} aria-hidden />}
      <span aria-live="polite" className="sr-only">{copied ? "copied" : ""}</span>
    </button>
  );
}

export function Field({ label, hint, error, children, htmlFor }: { label: string; hint?: ReactNode; error?: string; children: ReactNode; htmlFor: string }) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="block text-[13.5px] font-medium">
        {label}
      </label>
      {children}
      {hint ? <p className="text-[12.5px] text-muted">{hint}</p> : null}
      {error ? <p className="text-[12.5px] text-fail">{error}</p> : null}
    </div>
  );
}

export const inputCls =
  "w-full rounded-[var(--radius-control)] border border-line-strong bg-surface px-3 py-2 text-sm text-text placeholder:text-muted focus:border-kiro focus:outline-none focus:ring-4 focus:ring-kiro-soft";

export function Mono({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <code className={`font-mono text-[12.5px] ${className}`}>{children}</code>;
}

export function KeyValue({ items }: { items: [ReactNode, ReactNode][] }) {
  return (
    <dl className="divide-y divide-line text-sm">
      {items.map(([k, v], i) => (
        <div key={i} className="grid grid-cols-[minmax(120px,40%)_1fr] gap-4 py-2 first:pt-0 last:pb-0">
          <dt className="text-text-2">{k}</dt>
          <dd className="min-w-0 break-words text-text">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: ReactNode }) {
  return (
    <div className="rounded-[var(--radius-panel)] border border-line bg-surface p-4 shadow-card">
      <p className="text-[12.5px] text-text-2">{label}</p>
      <p className="mt-1 text-[26px] font-semibold tracking-[-0.03em]">{value}</p>
      {hint ? <p className="mt-0.5 text-[12.5px] text-muted">{hint}</p> : null}
    </div>
  );
}

export function Confirm({ open, title, body, confirmLabel, onConfirm, onCancel, danger, busy }: { open: boolean; title: string; body: ReactNode; confirmLabel: string; onConfirm: () => void; onCancel: () => void; danger?: boolean; busy?: boolean }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/30 p-4 backdrop-blur-[2px]" role="presentation" onKeyDown={(e) => e.key === "Escape" && onCancel()}>
      <div role="dialog" aria-modal="true" aria-labelledby="confirm-title" className="w-full max-w-md rounded-[var(--radius-card)] border border-line bg-surface p-6 shadow-[var(--shadow-float)]">
        <h2 id="confirm-title" className="text-lg font-semibold tracking-tight">
          {title}
        </h2>
        <div className="mt-2 text-sm text-text-2">{body}</div>
        <div className="mt-6 flex justify-end gap-2">
          <Button onClick={onCancel} autoFocus>
            Keep it
          </Button>
          <Button variant={danger ? "danger" : "primary"} onClick={onConfirm} busy={busy}>
            {confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}
