"use client";

import Link from "next/link";
import useSWR from "swr";
import { RunRow } from "@/components/run-row";
import { Empty, ErrorNote, LinkButton, Loading, PageHeader, Panel, Stat, Status } from "@/components/ui/primitives";
import { fetcher } from "@/lib/api";
import { OUTCOME_LABEL, outcomeTone, when } from "@/lib/format";
import type { Investigation } from "@/lib/types";

type Overview = {
  state_counts: Record<string, number>;
  outcome_counts: Record<string, number>;
  active: number;
  servers: number;
  recent: Investigation[];
  monitors: { id: string; name: string; status: string; last_outcome: string | null; next_due_at: string | null }[];
};
type Setup = { runner_connected: boolean; message: string; kiro: { version?: string; authenticated?: boolean } | null; runner: { versions: Record<string, string>; name: string } | null };

export default function OverviewPage() {
  const { data, error, isLoading, mutate } = useSWR("/overview", fetcher<Overview>, { refreshInterval: 5000 });
  const setup = useSWR("/setup/status", fetcher<Setup>);
  const o = data?.data;
  const s = setup.data?.data;
  return (
    <>
      <PageHeader
        title="Overview"
        description="Investigations in this workspace, the runner that executes them and the probes you monitor."
        actions={
          <>
            <LinkButton href="/app/examples">Run an example</LinkButton>
            <LinkButton href="/app/investigations/new" variant="primary">
              New investigation
            </LinkButton>
          </>
        }
      />
      {error ? <ErrorNote error={error} title="Could not load workspace." retry={() => mutate()} /> : null}
      {o ? (
        <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Stat label="Investigations" value={Object.values(o.state_counts).reduce((a, b) => a + b, 0)} hint={`${o.active} running now`} />
          <Stat label="Failures reproduced" value={(o.outcome_counts.failure_reproduced ?? 0) + (o.outcome_counts.repair_verified ?? 0)} hint="Kiro failed, reference passed" />
          <Stat label="Repairs verified" value={o.outcome_counts.repair_verified ?? 0} hint="Both clients passed after the fix" />
          <Stat label="Inconclusive" value={o.outcome_counts.inconclusive ?? 0} hint="Not enough evidence for a verdict" />
        </div>
      ) : null}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
        <Panel title="Recent investigations" actions={<Link href="/app/investigations" className="text-[13px] text-muted hover:text-text">All investigations</Link>}>
          {isLoading ? (
            <Loading label="Loading investigations…" />
          ) : o && o.recent.length ? (
            <ul className="-mx-3">{o.recent.map((inv) => <RunRow key={inv.id} inv={inv} />)}</ul>
          ) : o ? (
            <Empty action={<div className="flex gap-2"><LinkButton href="/app/servers/new">Add server</LinkButton><LinkButton href="/app/examples" variant="primary">Run an example</LinkButton></div>}>
              No investigations yet. Add an MCP server or run an example.
            </Empty>
          ) : null}
        </Panel>
        <div className="space-y-5">
          <Panel title="Runner">
            {s ? (
              <div className="space-y-2 text-sm">
                <Status tone={s.runner_connected && s.kiro?.authenticated ? "pass" : s.runner_connected ? "warn" : "fail"}>{s.message}</Status>
                {s.runner ? (
                  <p className="font-mono text-[12px] text-muted">
                    {s.runner.name}
                    <br />
                    MCP SDK {s.runner.versions?.mcp_sdk} · runner {s.runner.versions?.wiretrace_runner}
                  </p>
                ) : null}
                <Link href="/app/setup" className="text-[13px] text-ref underline underline-offset-2">
                  Open setup
                </Link>
              </div>
            ) : (
              <Loading label="Checking runner and Kiro installation…" />
            )}
          </Panel>
          <Panel title="Outcomes">
            {o && Object.keys(o.outcome_counts).length ? (
              <ul className="space-y-1.5">
                {Object.entries(o.outcome_counts).map(([k, v]) => (
                  <li key={k} className="flex items-center justify-between">
                    <Status tone={outcomeTone(k)}>{OUTCOME_LABEL[k] ?? k}</Status>
                    <span className="font-mono text-sm">{v}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted">Counts appear after the first completed investigation.</p>
            )}
            {o ? <p className="mt-3 text-[13px] text-muted">{o.active} active · {o.servers} {o.servers === 1 ? "server" : "servers"}</p> : null}
          </Panel>
          <Panel title="Monitors" actions={<Link href="/app/monitors" className="text-[13px] text-muted hover:text-text">Manage</Link>}>
            {o && o.monitors.length ? (
              <ul className="space-y-2 text-sm">
                {o.monitors.map((m) => (
                  <li key={m.id}>
                    <Link href={`/app/monitors/${m.id}`} className="font-medium hover:underline">{m.name}</Link>
                    <span className="block text-[12.5px] text-muted">{m.status} · last {m.last_outcome ?? "not run"} · next {when(m.next_due_at)}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted">No regression monitors. Save an approved probe to create one.</p>
            )}
          </Panel>
        </div>
      </div>
    </>
  );
}
