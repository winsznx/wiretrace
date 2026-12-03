"use client";

import {
  Activity,
  ArrowUpRight,
  BarChart3,
  FileText,
  FlaskConical,
  LayoutGrid,
  Plus,
  Radar,
  Server,
  Settings,
  Waypoints,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import useSWR from "swr";
import { fetcher } from "@/lib/api";
import { Brand } from "./brand";
import { SessionProvider, useSession } from "./session";
import { ThemeToggle } from "./theme-toggle";
import { ErrorNote, Loading } from "./ui/primitives";

const NAV = [
  { href: "/app", label: "Overview", icon: LayoutGrid },
  { href: "/app/investigations", label: "Investigations", icon: Activity },
  { href: "/app/servers", label: "Servers", icon: Server },
  { href: "/app/traces", label: "Traces", icon: Waypoints },
  { href: "/app/experiments", label: "Experiments", icon: FlaskConical },
  { href: "/app/reports", label: "Reports", icon: FileText },
  { href: "/app/monitors", label: "Monitors", icon: Radar },
];
const NAV_LOWER = [
  { href: "/app/evidence", label: "Evidence", icon: BarChart3 },
  { href: "/app/settings", label: "Settings", icon: Settings },
];
const TITLES: [string, string][] = [
  ["/app/investigations/new", "New investigation"],
  ["/app/investigations/compare", "Compare runs"],
  ["/app/investigations/", "Investigation"],
  ["/app/investigations", "Investigations"],
  ["/app/servers/new", "Import configuration"],
  ["/app/servers/", "Server"],
  ["/app/servers", "Servers"],
  ["/app/examples", "Examples"],
  ["/app/setup", "Setup"],
  ["/app/traces", "Traces"],
  ["/app/experiments", "Experiments"],
  ["/app/reports/", "Report"],
  ["/app/reports", "Reports"],
  ["/app/monitors/", "Monitor"],
  ["/app/monitors", "Monitors"],
  ["/app/evidence", "Evidence"],
  ["/app/settings", "Settings"],
  ["/app", "Overview"],
];

type SetupStatus = { environment: string; runner_connected: boolean; message: string; kiro: { version?: string; authenticated?: boolean } | null };

function NavItem({ href, label, icon: Icon, active }: { href: string; label: string; icon: typeof Activity; active: boolean }) {
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={`flex items-center gap-3 whitespace-nowrap rounded-xl px-3 py-2 text-[14px] transition-colors ${
        active ? "bg-surface font-medium text-text shadow-card" : "text-text-2 hover:bg-surface-sunken hover:text-text"
      }`}
    >
      <Icon size={17} strokeWidth={1.8} aria-hidden className={active ? "text-text" : "text-muted"} />
      {label}
    </Link>
  );
}

function RunnerCard() {
  const { session } = useSession();
  const { data } = useSWR(session ? "/setup/status" : null, fetcher<SetupStatus>, { refreshInterval: 10_000 });
  const s = data?.data;
  const ok = s?.runner_connected && s.kiro?.authenticated;
  return (
    <Link href="/app/setup" className="block rounded-2xl border border-line bg-surface p-3.5 shadow-card transition hover:border-line-strong" aria-label="Runner status, open setup">
      <span className="flex items-center gap-2 text-[13px] font-medium">
        <span aria-hidden className={`h-2 w-2 rounded-full ${ok ? "bg-pass" : s?.runner_connected ? "bg-warn" : s ? "bg-fail" : "bg-line-strong"}`} />
        {s ? (ok ? "Ready to run" : s.runner_connected ? "Kiro needs sign-in" : "Runner offline") : "Checking runner"}
      </span>
      <span className="mt-1 block text-[12px] leading-snug text-muted">
        {s?.kiro?.version ? `${s.environment} · ${s.kiro.version}` : s?.environment ?? "Local runner"}
      </span>
    </Link>
  );
}

function Shell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const { session, error } = useSession();
  const title = TITLES.find(([prefix]) => (prefix.endsWith("/") ? path.startsWith(prefix) : path === prefix || path.startsWith(prefix + "/")))?.[1] ?? "Workbench";
  const isActive = (href: string) => (href === "/app" ? path === "/app" : path.startsWith(href));
  const hosted = session?.mode === "hosted";
  return (
    <div className="min-h-dvh bg-bg md:grid md:grid-cols-[260px_1fr]">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-surface focus:px-3 focus:py-2">
        Skip to content
      </a>
      <aside className="md:sticky md:top-0 md:h-dvh">
        <div className="flex h-full flex-col gap-4 overflow-y-auto px-4 py-5">
          <div className="px-2">
            <Brand href="/" />
          </div>
          <div className="flex items-center gap-3 rounded-2xl border border-line bg-surface p-3 shadow-card">
            <span aria-hidden className="grid h-9 w-9 place-items-center rounded-xl bg-primary text-[13px] font-semibold text-primary-fg">
              {hosted ? "G" : "L"}
            </span>
            <span className="min-w-0">
              <span className="block truncate text-[14px] font-medium">{session ? (hosted ? "Guest workspace" : "Local workspace") : "Starting…"}</span>
              <span className="block truncate text-[12px] text-muted">{hosted ? "Kept for 24 hours" : "Runs on your machine"}</span>
            </span>
          </div>
          <nav aria-label="Workbench" className="flex gap-1 overflow-x-auto md:flex-col">
            {NAV.map((n) => <NavItem key={n.href} {...n} active={isActive(n.href)} />)}
          </nav>
          <Link href={hosted ? "/app/examples" : "/app/investigations/new"} className="flex h-11 items-center justify-center gap-2 rounded-full bg-primary text-[14px] font-medium text-primary-fg transition hover:opacity-90">
            <Plus size={16} aria-hidden />
            {hosted ? "Run an example" : "New investigation"}
          </Link>
          <div className="mt-auto hidden space-y-3 md:block">
            <div className="rounded-2xl border border-line bg-surface p-4 shadow-card">
              <p className="text-[13.5px] font-semibold tracking-tight">Evidence, not guesses.</p>
              <p className="mt-1 text-[12.5px] leading-snug text-text-2">A result only counts when both clients were observed making the call.</p>
              <Link href="/docs/verification" className="mt-3 flex items-center justify-between text-[12.5px] font-medium">
                How results are decided <ArrowUpRight size={14} aria-hidden />
              </Link>
            </div>
            <nav aria-label="More" className="space-y-1">
              {NAV_LOWER.map((n) => <NavItem key={n.href} {...n} active={isActive(n.href)} />)}
            </nav>
            <RunnerCard />
          </div>
        </div>
      </aside>
      <div className="min-w-0 p-2 md:py-3 md:pl-0 md:pr-3">
        <div className="min-h-[calc(100dvh-24px)] rounded-[var(--radius-card)] border border-line bg-canvas shadow-card">
          <div className="flex h-14 items-center justify-between gap-3 border-b border-line px-5 md:px-8">
            <p className="text-[14px] font-medium">{title}</p>
            <div className="flex items-center gap-1">
              <Link href="/docs" className="rounded-full px-3 py-1.5 text-[13px] text-text-2 hover:bg-surface-sunken hover:text-text">
                Docs
              </Link>
              <ThemeToggle />
            </div>
          </div>
          <main id="main" className="min-w-0 px-5 py-7 md:px-8 md:py-9">
            {error ? <ErrorNote error={error} title="Could not start a session" /> : session ? children : <Loading label="Starting your workspace…" />}
          </main>
        </div>
      </div>
    </div>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <SessionProvider>
      <Shell>{children}</Shell>
    </SessionProvider>
  );
}
