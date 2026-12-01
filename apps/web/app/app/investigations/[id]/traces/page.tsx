"use client";

import { use, useState } from "react";
import useSWR from "swr";
import { InvestigationFrame } from "@/components/investigation-frame";
import { PairView, pairsOf } from "@/components/pair-view";
import { Panel, inputCls } from "@/components/ui/primitives";
import { fetcher } from "@/lib/api";
import type { TraceEvent } from "@/lib/types";

export default function TracesPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [pairKey, setPairKey] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [derived, setDerived] = useState(true);
  return (
    <InvestigationFrame id={id}>
      {({ inv }) => {
        if (!inv) return null;
        const pairs = pairsOf(inv.trials);
        const current = pairs.find((p) => p.key === pairKey) ?? pairs[0];
        if (!current) return <p className="text-sm text-muted">No traffic observed yet.</p>;
        return (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center gap-3">
              <label className="text-sm text-muted" htmlFor="pair">Comparison</label>
              <select id="pair" className={inputCls + " max-w-sm"} value={current.key} onChange={(e) => setPairKey(e.target.value)}>
                {pairs.map((p) => (
                  <option key={p.key} value={p.key}>
                    {p.phase} pair {p.index + 1} · reference {p.reference?.code ?? "not run"} · Kiro {p.kiro?.code ?? "not run"}
                  </option>
                ))}
              </select>
            </div>
            <Panel title="Stage alignment">
              <PairView investigationId={inv.id} reference={current.reference} kiro={current.kiro} showEvents />
            </Panel>
            <div className="grid gap-5 lg:grid-cols-2">
              {(["reference", "kiro"] as const).map((side) => (
                <EventList key={side} id={inv.id} trialId={current[side]?.id} side={side} q={q} derived={derived} />
              ))}
            </div>
            <div className="flex flex-wrap items-center gap-4">
              <input className={inputCls + " max-w-xs"} placeholder="Search methods and summaries" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search trace events" />
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={derived} onChange={(e) => setDerived(e.target.checked)} />
                Show derived events
              </label>
            </div>
          </div>
        );
      }}
    </InvestigationFrame>
  );
}

function EventList({ id, trialId, side, q, derived }: { id: string; trialId?: string; side: "reference" | "kiro"; q: string; derived: boolean }) {
  const { data } = useSWR(trialId ? `/investigations/${id}/traces?trial_id=${trialId}` : null, fetcher<TraceEvent[]>);
  const events = (data?.data ?? []).filter((e) => (derived || e.observed) && (!q || `${e.method ?? ""} ${e.summary}`.toLowerCase().includes(q.toLowerCase())));
  const t0 = data?.data[0]?.mono_ns ?? 0;
  return (
    <Panel title={side === "reference" ? "Reference SDK trace" : "Kiro CLI trace"} actions={trialId ? <a className="text-[13px] text-ref underline underline-offset-2" href={`/api/v1/investigations/${id}/traces?trial_id=${trialId}`} download={`${side}-trace.json`}>Download safe trace</a> : null}>
      {!trialId ? (
        <p className="text-sm text-muted">Not run.</p>
      ) : !data ? (
        <p className="text-sm text-muted">Receiving trace events…</p>
      ) : events.length === 0 ? (
        <p className="text-sm text-muted">No events match. Missing observations are not failures.</p>
      ) : (
        <ol className="max-h-[520px] divide-y divide-line overflow-y-auto">
          {events.map((e) => (
            <li key={e.id} className="grid grid-cols-[64px_1fr] gap-2 py-1.5 text-[13px]">
              <span className="font-mono text-[11px] text-muted">+{((e.mono_ns - t0) / 1e6).toFixed(1)}ms</span>
              <span>
                <span className={`mr-1.5 font-mono text-[11px] ${e.direction === "c2s" ? "text-ref" : e.direction === "s2c" ? "text-kiro" : "text-muted"}`}>{e.direction === "c2s" ? "client" : e.direction === "s2c" ? "server" : e.source}</span>
                {e.method ? <code className="mr-1 font-mono text-[12px]">{e.method}</code> : null}
                <span className={e.status === "error" ? "text-fail" : ""}>{e.summary}</span>
                {e.truncated ? <span className="ml-1 text-warn">truncated</span> : null}
                {!e.observed ? <span className="ml-1 text-warn">derived</span> : null}
              </span>
            </li>
          ))}
        </ol>
      )}
    </Panel>
  );
}
