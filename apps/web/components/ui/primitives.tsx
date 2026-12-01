"use client";

import Link from "next/link";
import { useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import type { Tone } from "@/lib/format";
import type { ApiError } from "@/lib/api";

const toneText: Record<Tone, string> = {
  pass: "text-pass",
  fail: "text-fail",
  warn: "text-warn",
  muted: "text-muted",
  ref: "text-ref",
  kiro: "text-kiro",
};
const toneDot: Record<Tone, string> = {
  pass: "bg-pass",
  fail: "bg-fail",
  warn: "bg-warn",
  muted: "bg-muted",
  ref: "bg-ref",
  kiro: "bg-kiro",
};
const toneGlyph: Record<Tone, string> = { pass: "✓", fail: "✕", warn: "?", muted: "·", ref: "R", kiro: "K" };

/** Status always pairs color with a word and a glyph, never color alone. */
export function Status({ tone, children, title }: { tone: Tone; children: ReactNode; title?: string }) {
  return (
    <span title={title} className={`inline-flex items-center gap-1.5 text-[13px] font-medium ${toneText[tone]}`}>
      <span aria-hidden className={`inline-grid h-4 w-4 place-items-center rounded-full text-[10px] font-bold text-field ${toneDot[tone]}`}>
        {toneGlyph[tone]}
      </span>
      {children}
    </span>
  );
}

type Variant = "primary" | "secondary" | "ghost" | "danger";
const variants: Record<Variant, string> = {
  primary: "bg-ref text-field hover:brightness-110 font-semibold",
  secondary: "border border-line bg-panel-2 text-text hover:border-muted",
  ghost: "text-muted hover:text-text",
  danger: "border border-fail/60 text-fail hover:bg-fail/10",
};

export function Button({ variant = "secondary", busy, children, className = "", ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; busy?: boolean }) {
  return (
    <button
      {...rest}
      disabled={rest.disabled || busy}
      aria-busy={busy || undefined}
      className={`inline-flex h-9 items-center justify-center gap-2 rounded-md px-3.5 text-sm transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${variants[variant]} ${className}`}
    >
      {busy ? <span aria-hidden className="h-3 w-3 animate-spin rounded-full border-2 border-current border-t-transparent" /> : null}
      {children}
    </button>
  );
}

export function LinkButton({ href, variant = "secondary", children, className = "" }: { href: string; variant?: Variant; children: ReactNode; className?: string }) {
  const external = href.startsWith("http");
  const cls = `inline-flex h-9 items-center justify-center gap-2 rounded-md px-3.5 text-sm transition-colors ${variants[variant]} ${className}`;
  return external ? (
    <a href={href} className={cls} rel="noopener noreferrer" target="_blank">
      {children}
    </a>
  ) : (
    <Link href={href} className={cls}>
      {children}
    </Link>
  );
}

export function Panel({ children, className = "", title, actions }: { children: ReactNode; className?: string; title?: ReactNode; actions?: ReactNode }) {
  return (
    <section className={`rounded-lg border border-line bg-panel ${className}`}>
      {title ? (
        <header className="flex items-center justify-between gap-3 border-b border-line px-4 py-2.5">
          <h2 className="font-display text-[15px] font-semibold tracking-wide">{title}</h2>
          {actions}
        </header>
      ) : null}
      <div className="p-4">{children}</div>
    </section>
  );
}

export function PageHeader({ title, description, actions, crumbs }: { title: ReactNode; description?: ReactNode; actions?: ReactNode; crumbs?: { href: string; label: string }[] }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        {crumbs?.length ? (
          <nav aria-label="Breadcrumb" className="mb-1.5 text-[13px] text-muted">
            {crumbs.map((c, i) => (
              <span key={c.href}>
                {i > 0 ? <span aria-hidden className="mx-1.5">/</span> : null}
                <Link href={c.href} className="hover:text-text">
                  {c.label}
                </Link>
              </span>
            ))}
          </nav>
        ) : null}
        <h1 className="font-display text-[28px] font-semibold leading-tight">{title}</h1>
        {description ? <p className="mt-1 max-w-[72ch] text-muted">{description}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap gap-2">{actions}</div> : null}
    </div>
  );
}

export function Empty({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-3 rounded-lg border border-dashed border-line px-5 py-8 text-muted">
      <p>{children}</p>
      {action}
    </div>
  );
}

export function Loading({ label }: { label: string }) {
  return (
    <div role="status" aria-live="polite" className="space-y-2 py-2">
      <span className="sr-only">{label}</span>
      <p aria-hidden className="text-[13px] text-muted">{label}</p>
      <div aria-hidden className="h-3 w-2/3 animate-pulse rounded bg-panel-2" />
      <div aria-hidden className="h-3 w-1/2 animate-pulse rounded bg-panel-2" />
      <div aria-hidden className="h-3 w-3/5 animate-pulse rounded bg-panel-2" />
    </div>
  );
}

export function ErrorNote({ error, title, retry }: { error: unknown; title?: string; retry?: () => void }) {
  const e = error as ApiError | undefined;
  const status = e?.problem?.status;
  const message =
    status === 403 ? "You do not have access to this." : status === 404 ? "This could not be found." : e?.problem?.detail || (error instanceof Error ? error.message : "Something went wrong.");
  return (
    <div role="alert" className="rounded-lg border border-fail/50 bg-fail/5 px-4 py-3 text-sm">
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
          <button onClick={retry} className="text-sm text-ref underline underline-offset-2">
            Retry
          </button>
        ) : null}
        {e?.problem?.request_id ? <span className="font-mono text-[12px] text-muted">reference {e.problem.request_id.slice(0, 8)}</span> : null}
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
      className="inline-flex items-center gap-1.5 rounded border border-line px-1.5 py-0.5 font-mono text-[12px] text-muted hover:text-text"
      aria-label={`Copy ${label}`}
    >
      {display ?? value}
      <span aria-live="polite" className="text-[11px]">{copied ? "copied" : "copy"}</span>
    </button>
  );
}

export function Field({ label, hint, error, children, htmlFor }: { label: string; hint?: ReactNode; error?: string; children: ReactNode; htmlFor: string }) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="block text-sm font-medium">
        {label}
      </label>
      {children}
      {hint ? <p className="text-[13px] text-muted">{hint}</p> : null}
      {error ? <p className="text-[13px] text-fail">{error}</p> : null}
    </div>
  );
}

export const inputCls =
  "w-full rounded-md border border-line bg-field px-3 py-2 text-sm text-text placeholder:text-muted/70 focus:border-ref focus:outline-none";

export function Mono({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <code className={`font-mono text-[12.5px] ${className}`}>{children}</code>;
}

export function KeyValue({ items }: { items: [ReactNode, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[minmax(110px,max-content)_1fr] gap-x-4 gap-y-1.5 text-sm">
      {items.map(([k, v], i) => (
        <div key={i} className="contents">
          <dt className="text-muted">{k}</dt>
          <dd className="min-w-0 break-words">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Confirm({ open, title, body, confirmLabel, onConfirm, onCancel, danger, busy }: { open: boolean; title: string; body: ReactNode; confirmLabel: string; onConfirm: () => void; onCancel: () => void; danger?: boolean; busy?: boolean }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/60 p-4" role="presentation" onKeyDown={(e) => e.key === "Escape" && onCancel()}>
      <div role="dialog" aria-modal="true" aria-labelledby="confirm-title" className="w-full max-w-md rounded-lg border border-line bg-panel p-5 shadow-2xl">
        <h2 id="confirm-title" className="font-display text-lg font-semibold">
          {title}
        </h2>
        <div className="mt-2 text-sm text-muted">{body}</div>
        <div className="mt-5 flex justify-end gap-2">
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
