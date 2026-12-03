"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import useSWR from "swr";
import { Button, Empty, ErrorNote, Loading, PageHeader } from "@/components/ui/primitives";
import { apiSend, fetcher, type ApiError } from "@/lib/api";
import { OUTCOME_LABEL } from "@/lib/format";
import type { Example, Investigation } from "@/lib/types";

export default function ExamplesPage() {
  const router = useRouter();
  const { data, error, isLoading, mutate } = useSWR("/examples", fetcher<Example[]>);
  const [busy, setBusy] = useState<string | null>(null);
  const [runError, setRunError] = useState<ApiError | null>(null);
  const available = data?.meta.available as boolean | undefined;
  const reason = data?.meta.unavailable_reason as string | undefined;

  async function run(id: string) {
    setBusy(id);
    setRunError(null);
    try {
      const res = await apiSend<Investigation>("POST", `/examples/${id}/run`);
      router.push(`/app/investigations/${res.data.id}`);
    } catch (e) {
      setRunError(e as ApiError);
      setBusy(null);
    }
  }

  return (
    <>
      <PageHeader
        title="Examples"
        description="Curated scenarios that run real clients against small, labeled fixture servers. Each one opens a run you review before anything executes."
        crumbs={[{ href: "/app", label: "Overview" }]}
      />
      {isLoading ? <Loading label="Checking example availability…" /> : null}
      {error ? <ErrorNote error={error} retry={() => mutate()} /> : null}
      {runError ? <ErrorNote error={runError} /> : null}
      {data && !available ? <p className="mb-4 rounded-md border border-warn/40 bg-warn/5 px-3 py-2 text-sm text-warn">{reason}</p> : null}
      {data && data.data.length === 0 ? <Empty>No examples available.</Empty> : null}
      <ul className="divide-y divide-line rounded-lg border border-line bg-panel">
        {data?.data.map((ex) => (
          <li key={ex.id} className="grid gap-4 p-5 md:grid-cols-[minmax(0,1fr)_260px]">
            <div className="min-w-0">
              <h2 className="text-[17px] font-semibold tracking-tight">
                {ex.title}
                <span className="ml-2 rounded border border-warn/50 px-1.5 align-middle text-[11px] font-normal text-warn">{ex.label}</span>
              </h2>
              <p className="mt-1 max-w-[72ch] text-sm">{ex.summary}</p>
              {ex.inspired_by ? (
                <p className="mt-1 text-[13px] text-muted">
                  Based on a reported failure pattern:{" "}
                  <a href={ex.inspired_by.url} className="text-ref underline underline-offset-2" target="_blank" rel="noopener noreferrer">
                    {ex.inspired_by.title}
                  </a>
                </p>
              ) : null}
              <details className="mt-3">
                <summary className="cursor-pointer text-[13px] text-muted">Configuration and probe</summary>
                <pre className="mt-2 overflow-x-auto rounded-md border border-line bg-surface-muted p-3 font-mono text-[12px]">{JSON.stringify({ mcpServers: ex.config, probe: ex.probe }, null, 2)}</pre>
              </details>
            </div>
            <div className="space-y-2 text-sm">
              <p>
                <span className="text-muted">Designed to show:</span> {OUTCOME_LABEL[ex.expected_outcome] ?? ex.expected_outcome}
              </p>
              <p className="text-[13px] text-muted">{ex.cost_note}</p>
              <Button variant="primary" onClick={() => run(ex.id)} busy={busy === ex.id} disabled={!available}>
                Run example
              </Button>
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}
