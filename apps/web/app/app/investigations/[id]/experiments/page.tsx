"use client";

import { use, useState } from "react";
import useSWR from "swr";
import { InvestigationFrame } from "@/components/investigation-frame";
import { Button, Empty, ErrorNote, Field, KeyValue, Panel, Status, inputCls } from "@/components/ui/primitives";
import { apiSend, fetcher, type ApiError } from "@/lib/api";
import type { Experiment, InvestigationDetail } from "@/lib/types";

type Scopes = { baseline: string; version: number; experiments?: string; experiments_scope?: { max_pairs: number; mutations: string[] } };

const OUTCOME_TONE: Record<string, "fail" | "pass" | "warn" | "muted"> = { TARGET_FAIL: "fail", PASS: "pass", OTHER_FAIL: "warn", UNRESOLVED: "warn" };
const OUTCOME_WORD: Record<string, string> = {
  TARGET_FAIL: "Target failure preserved",
  PASS: "Both clients passed",
  OTHER_FAIL: "Different failure",
  UNRESOLVED: "Unresolved",
};

function Controls({ inv, refresh }: { inv: InvestigationDetail; refresh: () => Promise<unknown> }) {
  const scopes = useSWR(`/investigations/${inv.id}/scopes`, fetcher<Scopes>);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [mutations, setMutations] = useState<string[]>([]);
  const [timeoutValue, setTimeoutValue] = useState("20000");
  const [rationale, setRationale] = useState("");
  const approval = [...inv.approvals].reverse().find((a) => a.type === "experiments" && a.decision === "approved" && new Date(a.expires_at) > new Date());
  const open = inv.state === "baseline_complete" || inv.state === "awaiting_repair_approval";

  async function act(name: string, fn: () => Promise<unknown>) {
    setBusy(name);
    setError(null);
    try {
      await fn();
      await refresh();
      await scopes.mutate();
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setBusy(null);
    }
  }

  if (!inv.failure_signature) return <Empty>Experiments need a stable target failure. This investigation ended with a different outcome.</Empty>;
  const s = scopes.data?.data;
  return (
    <Panel title="Controlled experiments">
      {error ? <div className="mb-3"><ErrorNote error={error} /></div> : null}
      {!approval ? (
        <div className="space-y-3">
          <p className="max-w-[72ch] text-sm">
            Approve the experiment scope before Wiretrace or Kiro Crew runs anything. Experiments only remove or adjust the allowlisted elements below, always on disposable copies. Credentials, the command and sandboxing are never changed.
          </p>
          {s?.experiments_scope ? (
            <KeyValue
              items={[
                ["Allowed changes", <span key="m" className="font-mono text-[12px]">{s.experiments_scope.mutations.join(", ") || "none"}</span>],
                ["Paired trial budget", String(s.experiments_scope.max_pairs)],
                ["Scope hash", <code key="h" className="font-mono text-[12px]">{s.experiments}</code>],
              ]}
            />
          ) : null}
          <Button
            variant="primary"
            disabled={!open || !s?.experiments}
            busy={busy === "approve"}
            onClick={() => act("approve", () => apiSend("POST", `/investigations/${inv.id}/approvals`, { type: "experiments", scope_hash: s!.experiments, expected_version: s!.version, decision: "approved" }))}
          >
            Run approved experiments
          </Button>
        </div>
      ) : (
        <div className="space-y-5">
          <Status tone="pass">Experiments approved until {new Date(approval.expires_at).toLocaleTimeString()}.</Status>
          <div>
            <h3 className="text-sm font-semibold">Reduce the configuration</h3>
            <p className="mt-1 max-w-[72ch] text-sm text-muted">
              Removes groups of optional elements and keeps a removal only when both repeated trials reproduce the exact failure signature with a passing reference. Then it tests every remaining single removal and reruns the result fresh.
            </p>
            <Button className="mt-2" variant="primary" disabled={!open} busy={busy === "reduce"} onClick={() => act("reduce", () => apiSend("POST", `/investigations/${inv.id}/reduce`, { approval_id: approval.id }))}>
              Verify reduction
            </Button>
          </div>
          <form
            className="space-y-3 border-t border-line pt-4"
            onSubmit={(e) => {
              e.preventDefault();
              void act("experiment", () =>
                apiSend("POST", `/investigations/${inv.id}/experiments`, { mutation_ids: mutations, set_values: mutations.includes("set:timeout") ? { timeout: Number(timeoutValue) } : {}, rationale, approval_id: approval.id }),
              );
            }}
          >
            <h3 className="text-sm font-semibold">Test one hypothesis</h3>
            <fieldset className="space-y-1.5">
              <legend className="text-sm text-muted">Change</legend>
              {inv.allowed_mutations.map((m) => (
                <label key={m.id} className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={mutations.includes(m.id)} onChange={(e) => setMutations((prev) => (e.target.checked ? [...prev, m.id] : prev.filter((x) => x !== m.id)))} />
                  {m.label}
                </label>
              ))}
            </fieldset>
            {mutations.includes("set:timeout") ? (
              <Field label="Timeout value (ms)" htmlFor="tv">
                <input id="tv" className={inputCls + " max-w-40"} type="number" min={1000} max={120000} value={timeoutValue} onChange={(e) => setTimeoutValue(e.target.value)} />
              </Field>
            ) : null}
            <Field label="Hypothesis" htmlFor="hyp" hint="What you expect this change to show. Recorded with the result.">
              <input id="hyp" className={inputCls} value={rationale} onChange={(e) => setRationale(e.target.value)} placeholder="The connection timeout causes the startup failure" />
            </Field>
            <Button type="submit" disabled={!open || !mutations.length || !rationale.trim()} busy={busy === "experiment"}>
              Run experiment
            </Button>
          </form>
        </div>
      )}
    </Panel>
  );
}

export default function ExperimentsPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const list = useSWR(`/investigations/${id}/experiments`, fetcher<Experiment[]>, { refreshInterval: 3000 });
  return (
    <InvestigationFrame id={id}>
      {({ inv, mutate }) => {
        if (!inv) return null;
        const red = inv.reduction;
        const exps = list.data?.data ?? [];
        const used = inv.usage.pairs ?? 0;
        return (
          <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_380px]">
            <div className="min-w-0 space-y-5">
              {red ? (
                <Panel title="Reduced reproduction">
                  <p className="max-w-[72ch]">
                    Removed {red.removed_count} of {red.original_count} optional configuration elements while preserving the target failure.
                    {red.status === "1_minimal_for_declared_atoms" ? " Every remaining single removal was tested, and none preserved the failure." : ` Not proven minimal: ${red.reason}.`}
                  </p>
                  <KeyValue
                    items={[
                      ["Kept", red.final_atoms.length ? <span key="k" className="font-mono text-[12px]">{red.final_atoms.join(", ")}</span> : "No optional elements"],
                      ["Status", <span key="s" className="font-mono text-[12px]">{red.status}</span>],
                      ["Tests", `${red.tests_completed} run, ${red.unresolved} unresolved, ${red.cache_hits} cached`],
                      ["Budget reached", red.budget_exhausted ? "Yes" : "No"],
                    ]}
                  />
                  {inv.reduced_config ? (
                    <details className="mt-3">
                      <summary className="cursor-pointer text-[13px] text-muted">Reduced configuration</summary>
                      <pre className="mt-2 overflow-x-auto font-mono text-[12px]">{JSON.stringify(inv.reduced_config, null, 2)}</pre>
                    </details>
                  ) : null}
                </Panel>
              ) : null}
              <Panel title={`Experiment log (${exps.length})`}>
                {exps.length === 0 ? (
                  <p className="text-sm text-muted">No experiments run yet.</p>
                ) : (
                  <ol className="divide-y divide-line">
                    {exps.map((x) => (
                      <li key={x.id} className="py-2.5">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-sm font-medium">{x.label || x.hypothesis}</span>
                          {x.outcome ? <Status tone={OUTCOME_TONE[x.outcome] ?? "muted"}>{OUTCOME_WORD[x.outcome] ?? x.outcome}</Status> : <Status tone="muted">{x.status}</Status>}
                        </div>
                        <p className="mt-0.5 text-[13px] text-muted">
                          {x.kind === "controlled" ? `Hypothesis: ${x.hypothesis}` : x.hypothesis}
                          {x.cached ? " · cached result" : ""} · proposed by {x.proposed_by}
                          {x.worker_task_id ? ` · Crew task ${x.worker_task_id}` : ""}
                        </p>
                        {x.reason ? <p className="text-[12.5px] text-muted">{x.reason}</p> : null}
                      </li>
                    ))}
                  </ol>
                )}
              </Panel>
            </div>
            <div className="space-y-5">
              <Controls inv={inv} refresh={() => Promise.all([mutate(), list.mutate()])} />
              <p className="text-[13px] text-muted">
                {used} of {inv.budget.max_pairs} paired trials used. Each experiment runs {inv.budget.repetitions} fresh pairs.
              </p>
            </div>
          </div>
        );
      }}
    </InvestigationFrame>
  );
}
