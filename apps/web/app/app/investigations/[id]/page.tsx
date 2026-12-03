"use client";

import { use, useState } from "react";
import { InvestigationFrame } from "@/components/investigation-frame";
import { PairView, pairsOf } from "@/components/pair-view";
import { Button, ErrorNote, KeyValue, Panel, Status } from "@/components/ui/primitives";
import { apiSend, type ApiError } from "@/lib/api";
import { ACTIVE_STATES, STAGE_STATUS_PLAIN, ms, stagePlain } from "@/lib/format";
import type { InvestigationDetail } from "@/lib/types";

const STATE_LINE: Record<string, string> = {
  queued: "Queued. Waiting for a runner.",
  baseline_running: "Running the reference probe and the Kiro probe…",
  comparing: "Comparing observed evidence…",
  investigating: "Running an approved experiment…",
  reducing: "Reducing the configuration while preserving the target failure…",
  verifying_repair: "Repeating the original and repaired probes…",
  cancel_requested: "Cancelling. Waiting for the running trial to clean up…",
};

function ApprovalReview({ inv, onDone }: { inv: InvestigationDetail; onDone: () => Promise<unknown> }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const plan = inv.execution_plan as Record<string, unknown>;
  async function decide(decision: "approved" | "rejected") {
    setBusy(decision);
    setError(null);
    try {
      const appr = await apiSend<{ id: string }>("POST", `/investigations/${inv.id}/approvals`, { type: "baseline", scope_hash: inv.scope_hash, expected_version: inv.version, decision });
      if (decision === "approved") await apiSend("POST", `/investigations/${inv.id}/start`, { approval_id: appr.data.id }, { idempotencyKey: `start-${appr.data.id}` });
      await onDone();
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setBusy(null);
    }
  }
  return (
    <Panel title="Review before anything runs">
      <p className="mb-4 max-w-[72ch] text-sm text-muted">
        Approving starts {inv.budget.repetitions} paired trials. Each pair launches a fresh copy of the server for the reference client and another for Kiro CLI, and calls the read-only tool once. Nothing has executed yet.
      </p>
      <KeyValue
        items={[
          ["Command", <code key="c" className="font-mono text-[12.5px]">{String(plan.command ?? "")} {(plan.args as string[] | undefined)?.join(" ")}</code>],
          ["Environment keys", (plan.env_keys as string[]).length ? <code key="e" className="font-mono text-[12.5px]">{(plan.env_keys as string[]).join(", ")}</code> : "None"],
          ["Local secrets", (plan.secret_refs as string[]).length ? (plan.secret_refs as string[]).join(", ") : "None"],
          ["Connection timeout", plan.timeout ? `${String(plan.timeout)} ms (Kiro mcp.json field)` : "Not set"],
          ["Tool call", <code key="t" className="font-mono text-[12.5px]">{inv.probe.tool}({JSON.stringify(inv.probe.arguments)})</code>],
          ["Effects", "Read-only, confirmed by the operator"],
          ["Protocol", inv.probe.protocol_mode === "auto" ? "Reference negotiates the newest supported revision" : inv.probe.protocol_mode],
          ["Kiro flags", <code key="k" className="font-mono text-[12px]">{(inv.execution_plan.kiro_flags ?? []).join(" ")}</code>],
          ["Isolation", String(plan.isolation ?? "")],
          ["Budget", `${inv.budget.max_pairs} paired trials, ${inv.budget.max_trial_seconds} s per trial`],
          ["Scope hash", <code key="h" className="font-mono text-[12px]">{inv.scope_hash}</code>],
        ]}
      />
      {error ? <div className="mt-3"><ErrorNote error={error} /></div> : null}
      <div className="mt-5 flex gap-2">
        <Button variant="primary" onClick={() => decide("approved")} busy={busy === "approved"}>
          Review and start
        </Button>
        <Button onClick={() => decide("rejected")} busy={busy === "rejected"}>
          Reject
        </Button>
      </div>
    </Panel>
  );
}

export default function InvestigationPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [pairKey, setPairKey] = useState<string | null>(null);
  return (
    <InvestigationFrame id={id}>
      {({ inv, events, mutate }) => {
        if (!inv) return null;
        const pairs = pairsOf(inv.trials, "baseline");
        const current = pairs.find((p) => p.key === pairKey) ?? pairs[0];
        const line = STATE_LINE[inv.state];
        return (
          <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
            <div className="min-w-0 space-y-5">
              {inv.state === "awaiting_approval" ? <ApprovalReview inv={inv} onDone={() => mutate()} /> : null}
              {line ? (
                <p role="status" aria-live="polite" className="flex items-center gap-2 rounded-md border border-line bg-panel px-3 py-2 text-sm">
                  {ACTIVE_STATES.has(inv.state) ? <span aria-hidden className="h-2 w-2 animate-pulse rounded-full bg-ref" /> : null}
                  {line}
                </p>
              ) : null}
              {inv.summary ? (
                <Panel title="Result">
                  <p className="max-w-[72ch]">{inv.summary}</p>
                  {inv.first_divergence ? (
                    <p className="mt-2 text-sm text-text-2">
                      The first difference was at <strong className="text-text">{stagePlain(inv.first_divergence.stage)}</strong>: the reference client {STAGE_STATUS_PLAIN[inv.first_divergence.reference.status] ?? inv.first_divergence.reference.status}, Kiro {STAGE_STATUS_PLAIN[inv.first_divergence.kiro.status] ?? inv.first_divergence.kiro.status}. Start looking there; it is not necessarily the cause.
                    </p>
                  ) : null}
                  {inv.failure_signature ? (
                    <details className="mt-3">
                      <summary className="cursor-pointer text-[13px] text-muted">Technical details</summary>
                      <pre className="mt-2 overflow-x-auto font-mono text-[12px]">{JSON.stringify(inv.failure_signature, null, 2)}</pre>
                    </details>
                  ) : null}
                </Panel>
              ) : null}
              {pairs.length ? (
                <Panel
                  title="Baseline comparison"
                  actions={
                    pairs.length > 1 ? (
                      <label className="flex items-center gap-2 text-[13px] text-muted">
                        Pair
                        <select className="rounded-lg border border-line-strong bg-surface px-2 py-1 text-text" value={current?.key} onChange={(e) => setPairKey(e.target.value)}>
                          {pairs.map((p) => (
                            <option key={p.key} value={p.key}>
                              {p.index + 1}
                            </option>
                          ))}
                        </select>
                      </label>
                    ) : null
                  }
                >
                  {current ? <PairView investigationId={inv.id} reference={current.reference} kiro={current.kiro} /> : null}
                </Panel>
              ) : inv.state !== "awaiting_approval" ? (
                <Panel title="Baseline comparison">
                  <p className="text-sm text-muted">No traffic observed yet.</p>
                </Panel>
              ) : null}
              {inv.state === "baseline_complete" || inv.state === "awaiting_repair_approval" ? <InvestigatePrompt inv={inv} /> : null}
            </div>
            <aside className="space-y-5">
              <Panel title="Live activity">
                {events.length ? (
                  <ol className="max-h-[420px] space-y-1.5 overflow-y-auto text-[13px]" aria-live="polite">
                    {[...events].reverse().map((e) => (
                      <li key={e.seq} className="grid grid-cols-[auto_1fr] gap-2">
                        <span className="font-mono text-[11px] text-muted">{new Date(e.at).toLocaleTimeString()}</span>
                        <span>{e.message}</span>
                      </li>
                    ))}
                  </ol>
                ) : (
                  <p className="text-sm text-muted">Events appear here as they are recorded.</p>
                )}
              </Panel>
              <Panel title="Budget">
                <KeyValue
                  items={[
                    ["Paired trials", `${inv.usage.pairs ?? 0} of ${inv.budget.max_pairs}`],
                    ["Per trial", ms(inv.budget.max_trial_seconds * 1000)],
                    ["Repetitions", String(inv.budget.repetitions)],
                    ["Stable baseline", inv.baseline_stable == null ? "Not yet" : inv.baseline_stable ? "Yes" : "No"],
                    ["Crew session", inv.crew_session_id ?? "Not linked"],
                  ]}
                />
              </Panel>
            </aside>
          </div>
        );
      }}
    </InvestigationFrame>
  );
}

function InvestigatePrompt({ inv }: { inv: InvestigationDetail }) {
  return (
    <Panel title="Investigate failure">
      <p className="max-w-[72ch] text-sm">
        The target failure is stable. Approve bounded experiments to isolate it. Wiretrace then removes optional configuration elements one group at a time and keeps only removals that still reproduce the exact failure signature.
      </p>
      <div className="mt-3 flex flex-wrap gap-2">
        <a href={`/app/investigations/${inv.id}/experiments`} className="inline-flex h-10 items-center rounded-full bg-primary px-4 text-sm font-medium text-primary-fg">
          Investigate failure
        </a>
        <a href={`/app/investigations/${inv.id}/repair`} className="inline-flex h-10 items-center rounded-full border border-line-strong bg-surface px-4 text-sm font-medium">
          Review proposed repairs ({inv.repairs.length})
        </a>
      </div>
      {inv.state === "awaiting_repair_approval" ? <Status tone="warn">A repair is waiting for your review.</Status> : null}
    </Panel>
  );
}

