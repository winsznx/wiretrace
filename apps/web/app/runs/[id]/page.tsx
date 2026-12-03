"use client";

import Link from "next/link";
import { use, useState } from "react";
import useSWR from "swr";
import { PairView, pairsOf } from "@/components/pair-view";
import { SiteFooter, SiteHeader } from "@/components/site-header";
import { Chip, ErrorNote, KeyValue, LinkButton, Loading, Panel, Status } from "@/components/ui/primitives";
import { fetcher } from "@/lib/api";
import { OUTCOME_LABEL, STAGE_STATUS_PLAIN, outcomeTone, stagePlain, when } from "@/lib/format";
import type { Divergence, TrialRow } from "@/lib/types";

type SharedRun = {
  id: string;
  state: string;
  outcome: string | null;
  summary: string;
  scenario_id: string | null;
  scenario_label: string;
  server_name: string | null;
  config: Record<string, unknown> | null;
  first_divergence: Divergence | null;
  reduction: { removed_count: number; original_count: number; status: string; final_atoms: string[] } | null;
  repairs: { diff: string; status: string; summary: string | null }[];
  experiments: { label: string; outcome: string | null; kind: string; proposed_by: string }[];
  trials: TrialRow[];
  created_at: string;
  published_at: string;
};

export default function SharedRunPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { data, error, isLoading } = useSWR(`/public/runs/${id}`, fetcher<SharedRun>);
  const [pairKey, setPairKey] = useState<string | null>(null);
  const run = data?.data;
  const pairs = run ? pairsOf(run.trials, "baseline") : [];
  const current = pairs.find((p) => p.key === pairKey) ?? pairs[0];
  const kiroVersion = run?.trials.find((t) => t.side === "kiro")?.versions?.kiro_cli;
  return (
    <>
      <SiteHeader />
      <main id="main" className="mx-auto max-w-6xl px-5 py-12">
        {isLoading ? <Loading label="Loading shared run…" /> : null}
        {error ? <ErrorNote error={error} title="This shared run is not available" /> : null}
        {run ? (
          <>
            <Chip>Shared run · recorded {when(run.created_at)}</Chip>
            <h1 className="display mt-5 text-[36px] capitalize md:text-[48px]">{(run.scenario_id ?? run.server_name ?? "MCP investigation").replace(/-/g, " ")}</h1>
            <div className="mt-4 flex flex-wrap items-center gap-3 text-[14px] text-text-2">
              {run.outcome ? <Status tone={outcomeTone(run.outcome)}>{OUTCOME_LABEL[run.outcome] ?? run.outcome}</Status> : null}
              {kiroVersion ? <span className="font-mono text-[12.5px]">{kiroVersion}</span> : null}
              <span className="font-mono text-[12.5px]">run {run.id.slice(0, 8)}</span>
            </div>
            {run.scenario_label === "controlled" ? (
              <p className="mt-5 rounded-2xl border border-warn/30 bg-warn-soft px-4 py-3 text-sm">
                <span className="font-medium text-warn">Controlled test scenario.</span> Based on a reported failure pattern. This is not evidence that the historical defect still exists.
              </p>
            ) : null}
            <div className="mt-8 grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
              <div className="min-w-0 space-y-5">
                <Panel title="What happened">
                  <p className="text-[15px]">{run.summary || "No summary recorded."}</p>
                  {run.first_divergence ? (
                    <p className="mt-2 text-sm text-text-2">
                      The first difference was at <strong className="text-text">{stagePlain(run.first_divergence.stage)}</strong>: the reference client {STAGE_STATUS_PLAIN[run.first_divergence.reference.status] ?? run.first_divergence.reference.status}, Kiro {STAGE_STATUS_PLAIN[run.first_divergence.kiro.status] ?? run.first_divergence.kiro.status}.
                    </p>
                  ) : null}
                </Panel>
                {current ? (
                  <Panel
                    title="Both clients, step by step"
                    actions={
                      pairs.length > 1 ? (
                        <select aria-label="Choose a repeated run" className="rounded-lg border border-line-strong bg-surface px-2 py-1 text-[13px]" value={current.key} onChange={(e) => setPairKey(e.target.value)}>
                          {pairs.map((p) => <option key={p.key} value={p.key}>Run {p.index + 1}</option>)}
                        </select>
                      ) : null
                    }
                  >
                    <PairView investigationId={run.id} reference={current.reference} kiro={current.kiro} shared />
                  </Panel>
                ) : null}
                {run.repairs.length ? (
                  <Panel title="Proposed fix">
                    {run.repairs.map((r, i) => (
                      <div key={i} className="space-y-2">
                        <pre className="overflow-x-auto rounded-xl border border-line bg-surface-muted p-3 font-mono text-[12px]">{r.diff}</pre>
                        <p className={`text-sm ${r.status === "verified" ? "text-pass" : "text-text-2"}`}>{r.summary ?? `Status: ${r.status}`}</p>
                      </div>
                    ))}
                  </Panel>
                ) : null}
              </div>
              <aside className="space-y-5">
                <Panel title="About this run">
                  <KeyValue
                    items={[
                      ["Repeated runs", String(pairs.length)],
                      ["Experiments", String(run.experiments.length)],
                      ["Smallest failing setup", run.reduction ? `${run.reduction.removed_count} of ${run.reduction.original_count} settings removed` : "Not reduced"],
                      ["Shared", when(run.published_at)],
                    ]}
                  />
                </Panel>
                {run.config ? (
                  <Panel title="Server configuration">
                    <pre className="overflow-x-auto font-mono text-[11.5px]">{JSON.stringify(run.config, null, 2)}</pre>
                  </Panel>
                ) : null}
                <Panel title="Try it yourself">
                  <p className="text-sm text-text-2">Run the same example live in your browser, or set Wiretrace up next to your own Kiro CLI.</p>
                  <div className="mt-4 flex flex-wrap gap-2">
                    <LinkButton href="/app/examples" variant="primary" size="sm">Run a live example</LinkButton>
                    <LinkButton href="/docs/setup" size="sm">Set up</LinkButton>
                  </div>
                  <p className="mt-4 text-[12px] text-muted"><Link href="/docs/verification" className="underline underline-offset-2">How results are decided</Link></p>
                </Panel>
              </aside>
            </div>
          </>
        ) : null}
      </main>
      <SiteFooter />
    </>
  );
}
