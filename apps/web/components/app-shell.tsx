"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import useSWR from "swr";
import type { ReactNode } from "react";
import { fetcher } from "@/lib/api";
import { Brand } from "./brand";
import { SessionProvider, useSession } from "./session";
import { ThemeToggle } from "./theme-toggle";
import { ErrorNote, Loading } from "./ui/primitives";

const NAV = [
  { href: "/app", label: "Overview" },
  { href: "/app/servers", label: "Servers" },
  { href: "/app/investigations", label: "Investigations" },
  { href: "/app/traces", label: "Traces" },
  { href: "/app/experiments", label: "Experiments" },
  { href: "/app/reports", label: "Reports" },
  { href: "/app/monitors", label: "Monitors" },
  { href: "/app/evidence", label: "Evidence" },
  { href: "/app/settings", label: "Settings" },
];

type SetupStatus = { environment: string; runner_connected: boolean; message: string; kiro: { version?: string; authenticated?: boolean } | null };

function RunnerStatus() {
  const { session } = useSession();
  const { data } = useSWR(session ? "/setup/status" : null, fetcher<SetupStatus>, { refreshInterval: 10_000 });
  const s = data?.data;
  const ok = s?.runner_connected && s.kiro?.authenticated;
  return (
    <Link href="/app/setup" className="block rounded-md border border-line px-3 py-2 text-[12.5px] hover:border-muted" aria-label="Runner status, open setup">
      <span className="flex items-center gap-2">
        <span aria-hidden className={`h-2 w-2 rounded-full ${ok ? "bg-pass" : s?.runner_connected ? "bg-warn" : "bg-fail"}`} />
        {s ? (s.runner_connected ? "Runner connected" : "Runner offline") : "Checking runner…"}
      </span>
      {s?.kiro?.version ? <span className="mt-0.5 block truncate font-mono text-[11px] text-muted">{s.kiro.version}</span> : null}
    </Link>
  );
}

function Shell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const { session, error } = useSession();
  return (
    <div className="grid min-h-dvh grid-cols-1 md:grid-cols-[220px_1fr]">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded focus:bg-panel focus:px-3 focus:py-2">
        Skip to content
      </a>
      <aside className="border-b border-line bg-panel md:sticky md:top-0 md:h-dvh md:border-b-0 md:border-r">
        <div className="flex h-full flex-col gap-4 p-4">
          <Brand href="/app" />
          <p className="text-[12px] text-muted">
            {session ? session.environment : "Starting session…"}
            {session?.workspace.mode === "guest" ? " · guest workspace, kept 24 hours" : ""}
          </p>
          <nav aria-label="Workbench" className="flex gap-1 overflow-x-auto md:flex-col">
            {NAV.map((n) => {
              const active = n.href === "/app" ? path === "/app" : path.startsWith(n.href);
              return (
                <Link
                  key={n.href}
                  href={n.href}
                  aria-current={active ? "page" : undefined}
                  className={`whitespace-nowrap rounded-md px-2.5 py-1.5 text-sm ${active ? "bg-panel-2 font-medium text-text" : "text-muted hover:text-text"}`}
                >
                  {n.label}
                </Link>
              );
            })}
          </nav>
          <div className="mt-auto hidden space-y-2 md:block">
            <RunnerStatus />
            <div className="flex items-center justify-between">
              <Link href="/docs" className="text-[13px] text-muted hover:text-text">
                Help
              </Link>
              <ThemeToggle />
            </div>
          </div>
        </div>
      </aside>
      <main id="main" className="min-w-0 px-4 py-6 md:px-8 md:py-8">
        {error ? <ErrorNote error={error} title="Could not start a session" /> : session ? children : <Loading label="Starting your workspace…" />}
      </main>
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
