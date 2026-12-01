"use client";

import Link from "next/link";
import useSWR from "swr";
import { Empty, ErrorNote, Loading, PageHeader } from "@/components/ui/primitives";
import { fetcher } from "@/lib/api";
import { when } from "@/lib/format";
import type { Experiment } from "@/lib/types";

export default function AllExperimentsPage() {
  const { data, error, isLoading } = useSWR("/experiments?limit=100", fetcher<Experiment[]>);
  return (
    <>
      <PageHeader title="Experiments" description="Every controlled change Wiretrace tested, including the ones that did not reproduce the failure." />
      {error ? <ErrorNote error={error} /> : null}
      {isLoading ? <Loading label="Loading experiments…" /> : null}
      {data && !data.data.length ? <Empty>No experiments run yet.</Empty> : null}
      {data?.data.length ? (
        <table className="w-full rounded-lg border border-line bg-panel text-sm">
          <thead><tr className="text-left text-muted"><th className="px-4 py-2 font-normal">Change</th><th className="px-4 py-2 font-normal">Outcome</th><th className="hidden px-4 py-2 font-normal md:table-cell">Proposed by</th><th className="hidden px-4 py-2 font-normal md:table-cell">When</th></tr></thead>
          <tbody>
            {data.data.map((x) => (
              <tr key={x.id} className="border-t border-line">
                <td className="px-4 py-2"><Link className="hover:underline" href={`/app/investigations/${x.investigation_id}/experiments`}>{x.label || x.hypothesis}</Link></td>
                <td className="px-4 py-2 font-mono text-[12px]">{x.outcome ?? x.status}{x.cached ? " (cached)" : ""}</td>
                <td className="hidden px-4 py-2 md:table-cell">{x.proposed_by}</td>
                <td className="hidden px-4 py-2 text-muted md:table-cell">{when(x.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
    </>
  );
}
