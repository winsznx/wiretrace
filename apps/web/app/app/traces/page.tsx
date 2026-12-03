"use client";

import Link from "next/link";
import { useState } from "react";
import useSWR from "swr";
import { Empty, ErrorNote, Loading, PageHeader, Status, inputCls } from "@/components/ui/primitives";
import { fetcher } from "@/lib/api";
import { codeTone, ms, when } from "@/lib/format";

type Row = { id: string; investigation_id: string; side: string; phase: string; code: string; reason: string; stage: string | null; duration_ms: number; created_at: string };

export default function AllTracesPage() {
  const [side, setSide] = useState("");
  const { data, error, isLoading } = useSWR(`/traces?limit=100${side ? `&side=${side}` : ""}`, fetcher<Row[]>);
  return (
    <>
      <PageHeader title="Traces" description="Recent trials across the workspace. Open one to see its wire-level events and the stage alignment." />
      <select className={inputCls + " mb-4 max-w-48"} value={side} onChange={(e) => setSide(e.target.value)} aria-label="Filter by client">
        <option value="">Both clients</option>
        <option value="reference">Reference SDK</option>
        <option value="kiro">Kiro CLI</option>
      </select>
      {error ? <ErrorNote error={error} /> : null}
      {isLoading ? <Loading label="Loading trials…" /> : null}
      {data && !data.data.length ? <Empty>No traffic observed yet.</Empty> : null}
      {data?.data.length ? (
        <ul className="divide-y divide-line rounded-lg border border-line bg-panel">
          {data.data.map((t) => (
            <li key={t.id}>
              <Link href={`/app/investigations/${t.investigation_id}/traces`} className="grid gap-2 px-4 py-2.5 hover:bg-surface-muted md:grid-cols-[120px_110px_1fr_160px]">
                <span className={t.side === "kiro" ? "text-kiro" : "text-ref"}>{t.side === "kiro" ? "Kiro CLI" : "Reference SDK"}</span>
                <Status tone={codeTone(t.code)}>{t.code}</Status>
                <span className="truncate text-sm">{t.reason}</span>
                <span className="text-[13px] text-muted">{t.phase} · {ms(t.duration_ms)} · {when(t.created_at)}</span>
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
    </>
  );
}
