"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import useSWR from "swr";
import { ErrorNote, Loading, PageHeader, Panel } from "@/components/ui/primitives";
import { fetcher } from "@/lib/api";

type Compare = { fields: Record<string, { a: unknown; b: unknown; same: boolean }>; versions: { a: Record<string, string>; b: Record<string, string> }; comparable: boolean; notes: string[]; a: { id: string }; b: { id: string } };

function CompareView() {
  const sp = useSearchParams();
  const a = sp.get("a");
  const b = sp.get("b");
  const { data, error } = useSWR(a && b ? `/investigations/compare?a=${a}&b=${b}` : null, fetcher<Compare>);
  if (!a || !b) return <p className="text-sm text-muted">Choose two runs from the investigations list.</p>;
  if (error) return <ErrorNote error={error} />;
  if (!data) return <Loading label="Comparing runs…" />;
  const c = data.data;
  return (
    <Panel title={c.comparable ? "Comparable runs" : "Runs with different inputs"}>
      {c.notes.length ? <ul className="mb-4 list-disc pl-5 text-sm text-warn">{c.notes.map((n) => <li key={n}>{n}</li>)}</ul> : null}
      <table className="w-full table-fixed text-sm">
        <thead>
          <tr className="text-left text-muted">
            <th className="w-40 py-1.5 font-normal">Field</th>
            <th className="py-1.5 font-mono text-[12px] font-normal">{c.a.id.slice(0, 8)}</th>
            <th className="py-1.5 font-mono text-[12px] font-normal">{c.b.id.slice(0, 8)}</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(c.fields).map(([k, v]) => (
            <tr key={k} className={`border-t border-line align-top ${v.same ? "" : "bg-warn/5"}`}>
              <td className="py-2">{k.replace(/_/g, " ")}{v.same ? "" : <span className="ml-1 text-warn">differs</span>}</td>
              <td className="py-2"><pre className="whitespace-pre-wrap break-words font-mono text-[11.5px]">{JSON.stringify(v.a, null, 1)}</pre></td>
              <td className="py-2"><pre className="whitespace-pre-wrap break-words font-mono text-[11.5px]">{JSON.stringify(v.b, null, 1)}</pre></td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  );
}

export default function ComparePage() {
  return (
    <>
      <PageHeader title="Compare runs" crumbs={[{ href: "/app/investigations", label: "Investigations" }]} />
      <Suspense fallback={<Loading label="Comparing runs…" />}>
        <CompareView />
      </Suspense>
    </>
  );
}
