"use client";

import Link from "next/link";
import useSWR from "swr";
import { Empty, ErrorNote, LinkButton, Loading, PageHeader, Status } from "@/components/ui/primitives";
import { fetcher } from "@/lib/api";
import { bytes, when } from "@/lib/format";
import type { Artifact } from "@/lib/types";

export default function ReportsPage() {
  const { data, error, isLoading, mutate } = useSWR("/reports", fetcher<Artifact[]>);
  return (
    <>
      <PageHeader title="Reports" description="Sanitized reproduction packages generated from stored evidence. Review each before sharing." />
      {error ? <ErrorNote error={error} retry={() => mutate()} /> : null}
      {isLoading ? <Loading label="Loading reports…" /> : null}
      {data && !data.data.length ? <Empty action={<LinkButton href="/app/investigations">Open investigations</LinkButton>}>Complete an investigation to generate a report.</Empty> : null}
      {data?.data.length ? (
        <ul className="divide-y divide-line rounded-lg border border-line bg-panel">
          {data.data.map((a) => (
            <li key={a.id} className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
              <span>
                <Link href={`/app/reports/${a.id}`} className="font-medium hover:underline">Reproduction {a.id.slice(0, 8)}</Link>
                <span className="block text-[13px] text-muted">investigation {a.investigation_id.slice(0, 8)} · {when(a.created_at)} · {bytes(a.size)}</span>
              </span>
              <Status tone={a.status === "ready" ? "pass" : a.status === "blocked" ? "fail" : "warn"}>{a.status === "ready" ? "Ready" : a.status === "blocked" ? "Export blocked" : a.status}</Status>
            </li>
          ))}
        </ul>
      ) : null}
    </>
  );
}
