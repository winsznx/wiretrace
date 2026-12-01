"use client";

import Link from "next/link";
import { useState } from "react";
import useSWR from "swr";
import { RunRow } from "@/components/run-row";
import { Button, Empty, ErrorNote, LinkButton, Loading, PageHeader, inputCls } from "@/components/ui/primitives";
import { fetcher } from "@/lib/api";
import { OUTCOME_LABEL } from "@/lib/format";
import type { Investigation } from "@/lib/types";

export default function InvestigationsPage() {
  const [state, setState] = useState("");
  const [outcome, setOutcome] = useState("");
  const [q, setQ] = useState("");
  const [cursors, setCursors] = useState<string[]>([]);
  const params = new URLSearchParams({ limit: "25" });
  if (state) params.set("state", state);
  if (outcome) params.set("outcome", outcome);
  if (q) params.set("q", q);
  const cursor = cursors[cursors.length - 1];
  if (cursor) params.set("cursor", cursor);
  const { data, error, isLoading, mutate } = useSWR(`/investigations?${params}`, fetcher<Investigation[]>, { refreshInterval: 5000 });
  const next = data?.meta.next_cursor as string | null | undefined;
  const [compare, setCompare] = useState<string[]>([]);
  return (
    <>
      <PageHeader
        title="Investigations"
        description="Every run in this workspace. Completed runs are immutable; retrying creates a new run linked to the old one."
        actions={<LinkButton href="/app/investigations/new" variant="primary">New investigation</LinkButton>}
      />
      <div className="mb-4 flex flex-wrap gap-3">
        <input className={inputCls + " max-w-xs"} placeholder="Search summaries and scenarios" value={q} onChange={(e) => { setQ(e.target.value); setCursors([]); }} aria-label="Search investigations" />
        <select className={inputCls + " max-w-48"} value={state} onChange={(e) => { setState(e.target.value); setCursors([]); }} aria-label="Filter by state">
          <option value="">Any state</option>
          <option value="active">Active</option>
          <option value="awaiting_approval">Awaiting approval</option>
          <option value="completed">Completed</option>
          <option value="cancelled">Cancelled</option>
          <option value="failed">Failed</option>
          <option value="interrupted">Interrupted</option>
        </select>
        <select className={inputCls + " max-w-56"} value={outcome} onChange={(e) => { setOutcome(e.target.value); setCursors([]); }} aria-label="Filter by outcome">
          <option value="">Any outcome</option>
          {Object.entries(OUTCOME_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        {compare.length === 2 ? (
          <LinkButton href={`/app/investigations/compare?a=${compare[0]}&b=${compare[1]}`}>Compare selected</LinkButton>
        ) : (
          <span className="self-center text-[13px] text-muted">Select two completed runs to compare.</span>
        )}
      </div>
      {error ? <ErrorNote error={error} title="Could not load runs." retry={() => mutate()} /> : null}
      {isLoading ? <Loading label="Loading runs…" /> : null}
      {data && data.data.length === 0 ? <Empty>No runs match these filters.</Empty> : null}
      {data && data.data.length ? (
        <ul className="rounded-lg border border-line bg-panel p-1">
          {data.data.map((inv) => (
            <div key={inv.id} className="flex items-center gap-1">
              <input
                type="checkbox"
                className="ml-2"
                aria-label={`Select ${inv.id.slice(0, 8)} for comparison`}
                checked={compare.includes(inv.id)}
                disabled={!["completed", "cancelled", "failed", "interrupted"].includes(inv.state)}
                onChange={(e) => setCompare((p) => (e.target.checked ? [...p, inv.id].slice(-2) : p.filter((x) => x !== inv.id)))}
              />
              <div className="min-w-0 flex-1"><RunRow inv={inv} /></div>
            </div>
          ))}
        </ul>
      ) : null}
      <div className="mt-4 flex gap-2">
        <Button disabled={!cursors.length} onClick={() => setCursors((c) => c.slice(0, -1))}>Previous</Button>
        <Button disabled={!next} onClick={() => next && setCursors((c) => [...c, next])}>Next</Button>
        <Link href="/app/examples" className="ml-auto self-center text-[13px] text-muted hover:text-text">Run an example instead</Link>
      </div>
    </>
  );
}
