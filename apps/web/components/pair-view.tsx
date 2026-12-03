"use client";

import { useMemo, useState } from "react";
import useSWR from "swr";
import { fetcher } from "@/lib/api";
import { codeTone, ms, stagePlain } from "@/lib/format";
import { firstDivergence, lane, STAGE_LABEL, type Comparable } from "@/lib/stages";
import type { TraceEvent, TrialRow } from "@/lib/types";
import { LaneTrace } from "./lane-trace";
import { Loading, Status } from "./ui/primitives";

export function pairsOf(trials: TrialRow[], phase?: string) {
  const map = new Map<string, { key: string; phase: string; index: number; reference?: TrialRow; kiro?: TrialRow }>();
  for (const t of trials) {
    if (phase && t.phase !== phase) continue;
    const key = `${t.phase}:${t.pair_index}:${t.experiment_id ?? ""}:${t.repair_id ?? ""}`;
    const entry = map.get(key) ?? { key, phase: t.phase, index: t.pair_index };
    entry[t.side] = t;
    map.set(key, entry);
  }
  return [...map.values()];
}

export function PairView({ investigationId, reference, kiro, showEvents = true, shared = false }: { investigationId: string; reference?: TrialRow; kiro?: TrialRow; showEvents?: boolean; shared?: boolean }) {
  const base = shared ? `/public/runs/${investigationId}/traces` : `/investigations/${investigationId}/traces`;
  const refTrace = useSWR(reference ? `${base}?trial_id=${reference.id}` : null, fetcher<TraceEvent[]>);
  const kiroTrace = useSWR(kiro ? `${base}?trial_id=${kiro.id}` : null, fetcher<TraceEvent[]>);
  const [selected, setSelected] = useState<{ side: "reference" | "kiro"; stage: Comparable } | null>(null);
  const refLane = useMemo(() => lane(refTrace.data?.data ?? []), [refTrace.data]);
  const kiroLane = useMemo(() => lane(kiroTrace.data?.data ?? []), [kiroTrace.data]);
  const noKiroEvidence = kiro && (kiroTrace.data?.data.length ?? 0) === 0;
  const divergence = noKiroEvidence ? null : firstDivergence(refLane, kiroLane);
  const selectedEvents = selected ? (selected.side === "reference" ? refLane : kiroLane).find((c) => c.stage === selected.stage)?.events ?? [] : [];

  if (refTrace.isLoading || kiroTrace.isLoading) return <Loading label="Receiving trace events…" />;
  return (
    <div className="space-y-4">
      <LaneTrace reference={refLane} kiro={kiroLane} divergence={divergence} selected={selected} onSelect={(side, stage) => setSelected({ side, stage })} caption="Select a stage to inspect its events." />
      <div className="grid gap-3 md:grid-cols-2">
        {[reference, kiro].map((t, i) => (
          <div key={i} className={`rounded-2xl border-l-4 bg-surface-muted px-4 py-3 ${i === 0 ? "border-ref" : "border-kiro"}`}>
            <p className="text-[13px] font-semibold">{i === 0 ? "Reference SDK" : "Kiro CLI"}</p>
            {t ? (
              <>
                <Status tone={codeTone(t.code)}>{t.code}</Status>
                <p className="mt-1 text-sm">{t.reason}</p>
                <p className="mt-1 font-mono text-[12px] text-muted">
                  {ms(t.duration_ms)}
                  {t.protocol_version ? ` · protocol ${t.protocol_version}` : ""}
                  {t.versions?.kiro_cli ? ` · ${t.versions.kiro_cli}` : ""}
                  {t.stage ? ` · ${stagePlain(t.stage)}` : ""}
                </p>
                {t.notes?.length ? (
                  <ul className="mt-2 space-y-1 text-[12.5px] text-text-2">
                    {t.notes.map((n) => <li key={n}>· {n.charAt(0).toUpperCase() + n.slice(1)}</li>)}
                  </ul>
                ) : null}
              </>
            ) : (
              <p className="text-sm text-muted">Not run yet.</p>
            )}
          </div>
        ))}
      </div>
      {noKiroEvidence && kiro ? <p className="text-sm text-warn">The Kiro trial produced no observations, so there is nothing to compare stage by stage.</p> : null}
      {showEvents && selected ? (
        <div className="rounded-md border border-line">
          <p className="border-b border-line px-3 py-2 text-sm font-medium">
            {selected.side === "reference" ? "Reference" : "Kiro"} · {STAGE_LABEL[selected.stage]} · {selectedEvents.length} events
          </p>
          <ul className="max-h-80 divide-y divide-line overflow-y-auto">
            {selectedEvents.map((e) => (
              <li key={e.id} className="px-3 py-2">
                <p className="text-sm">
                  <span className="font-mono text-[12px] text-muted">#{e.seq} {e.direction} </span>
                  {e.method ? <span className="font-mono text-[12.5px]">{e.method} </span> : null}
                  {e.summary}
                  {!e.observed ? <span className="ml-2 text-[12px] text-warn">derived</span> : null}
                </p>
                {e.payload != null ? <pre className="mt-1 max-h-40 overflow-auto font-mono text-[11.5px] text-muted">{JSON.stringify(e.payload, null, 2)}</pre> : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
