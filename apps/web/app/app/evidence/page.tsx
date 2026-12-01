"use client";

import useSWR from "swr";
import { Empty, ErrorNote, KeyValue, Loading, PageHeader, Panel } from "@/components/ui/primitives";
import { fetcher } from "@/lib/api";
import { OUTCOME_LABEL, ms } from "@/lib/format";

type Evidence = {
  investigations: number;
  trials: { total: number; by_code: Record<string, number>; kiro_by_code: Record<string, number>; unresolved_reasons: Record<string, number> };
  outcomes_by_scenario: Record<string, Record<string, number>>;
  repairs: { proposed: number; verified: number; unverified: number; rejected: number };
  reductions: { original: number; final: number; status: string; tests: number; unresolved: number }[];
  kiro_trial_median_ms: number | null;
  environment_matrix: { kiro_cli: string; mcp_sdk: string; protocol: string; trials: number }[];
  build: { commit: string; repo: string };
};

export default function EvidencePage() {
  const { data, error, isLoading, mutate } = useSWR("/evidence", fetcher<Evidence>);
  return (
    <>
      <PageHeader title="Evidence" description="Measured results computed from the trials stored in this workspace. Misses and unresolved runs are counted, not hidden." />
      {error ? <ErrorNote error={error} title="Evidence unavailable." retry={() => mutate()} /> : null}
      {isLoading ? <Loading label="Loading measured results…" /> : null}
      {data && data.data.trials.total === 0 ? <Empty>No measured results for this environment yet.</Empty> : null}
      {data && data.data.trials.total > 0 ? (
        <div className="grid gap-5 lg:grid-cols-2">
          <Panel title="Trials">
            <KeyValue
              items={[
                ["Investigations", String(data.data.investigations)],
                ["Trials", String(data.data.trials.total)],
                ["All trials by result", Object.entries(data.data.trials.by_code).map(([k, v]) => `${k} ${v}`).join(", ")],
                ["Kiro trials by result", Object.entries(data.data.trials.kiro_by_code).map(([k, v]) => `${k} ${v}`).join(", ") || "None"],
                ["Unresolved reasons", Object.entries(data.data.trials.unresolved_reasons).map(([k, v]) => `${k} ${v}`).join(", ") || "None"],
                ["Median Kiro trial", ms(data.data.kiro_trial_median_ms)],
              ]}
            />
          </Panel>
          <Panel title="Outcomes by scenario">
            <table className="w-full text-sm">
              <tbody>
                {Object.entries(data.data.outcomes_by_scenario).map(([scenario, counts]) => (
                  <tr key={scenario} className="border-t border-line first:border-0">
                    <td className="py-1.5 pr-3">{scenario}</td>
                    <td className="py-1.5">{Object.entries(counts).map(([k, v]) => `${OUTCOME_LABEL[k] ?? k}: ${v}`).join(", ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Panel>
          <Panel title="Repairs and reductions">
            <KeyValue items={[["Repairs verified / proposed", `${data.data.repairs.verified} / ${data.data.repairs.proposed}`], ["Not verified", String(data.data.repairs.unverified)], ["Rejected", String(data.data.repairs.rejected)]]} />
            {data.data.reductions.length ? (
              <ul className="mt-3 space-y-1 text-sm">{data.data.reductions.map((r, i) => <li key={i}>{r.original} to {r.final} elements · {r.status} · {r.tests} tests, {r.unresolved} unresolved</li>)}</ul>
            ) : null}
          </Panel>
          <Panel title="Environment matrix">
            <table className="w-full text-sm">
              <thead><tr className="text-left text-muted"><th className="font-normal">Kiro CLI</th><th className="font-normal">MCP SDK</th><th className="font-normal">Protocol</th><th className="font-normal">Trials</th></tr></thead>
              <tbody>{data.data.environment_matrix.map((r, i) => <tr key={i} className="border-t border-line font-mono text-[12px]"><td className="py-1">{r.kiro_cli}</td><td>{r.mcp_sdk}</td><td>{r.protocol}</td><td>{r.trials}</td></tr>)}</tbody>
            </table>
            <p className="mt-3 text-[12.5px] text-muted">Build {data.data.build.commit} from {data.data.build.repo}. Results apply to these versions only.</p>
          </Panel>
        </div>
      ) : null}
    </>
  );
}
