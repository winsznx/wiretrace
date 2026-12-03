"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";
import { useInvestigation } from "@/lib/hooks";
import { apiSend, type ApiError } from "@/lib/api";
import { ACTIVE_STATES, OUTCOME_LABEL, STATE_LABEL, TERMINAL_STATES, outcomeTone } from "@/lib/format";
import type { Artifact, InvestigationDetail } from "@/lib/types";
import { useRouter } from "next/navigation";
import { Button, Confirm, CopyText, ErrorNote, Loading, PageHeader, Status } from "./ui/primitives";

export function InvestigationFrame({ id, children }: { id: string; children: (ctx: ReturnType<typeof useInvestigation>) => ReactNode }) {
  const ctx = useInvestigation(id);
  const path = usePathname();
  const router = useRouter();
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<ApiError | null>(null);
  const [shared, setShared] = useState(false);
  const { inv, error, isLoading, mutate } = ctx;

  if (error) return <ErrorNote error={error} retry={() => mutate()} />;
  if (isLoading || !inv) return <Loading label="Loading investigation…" />;

  async function act(name: string, fn: () => Promise<void>) {
    setBusy(name);
    setActionError(null);
    try {
      await fn();
      await mutate();
    } catch (e) {
      setActionError(e as ApiError);
    } finally {
      setBusy(null);
    }
  }

  const base = `/app/investigations/${inv.id}`;
  const tabs = [
    { href: base, label: "Run" },
    { href: `${base}/traces`, label: "Traces" },
    { href: `${base}/experiments`, label: "Experiments" },
    { href: `${base}/repair`, label: "Repair" },
  ];
  const title = inv.scenario_id ? inv.scenario_id.replace(/-/g, " ") : `${inv.server_name ?? "Server"} · ${inv.probe.tool}`;
  const canExport = !!inv.failure_signature || inv.outcome === "repair_verified";

  return (
    <>
      <PageHeader
        crumbs={[{ href: "/app/investigations", label: "Investigations" }]}
        title={<span className="capitalize">{title}</span>}
        description={
          <span className="flex flex-wrap items-center gap-3">
            <span>{STATE_LABEL[inv.state] ?? inv.state}</span>
            {inv.outcome ? <Status tone={outcomeTone(inv.outcome)}>{OUTCOME_LABEL[inv.outcome] ?? inv.outcome}</Status> : null}
            <CopyText value={inv.id} label="run ID" display={inv.id.slice(0, 8)} />
            {ctx.connection === "reconnecting" ? <span className="text-warn">Connection lost. Reconnecting…</span> : null}
          </span>
        }
        actions={
          <>
            {ACTIVE_STATES.has(inv.state) || inv.state === "baseline_complete" || inv.state === "awaiting_repair_approval" ? (
              <Button variant="danger" onClick={() => setConfirmCancel(true)}>Cancel run</Button>
            ) : null}
            {TERMINAL_STATES.has(inv.state) ? (
              <Button
                busy={busy === "retry"}
                onClick={() => act("retry", async () => {
                  const res = await apiSend<InvestigationDetail>("POST", `/investigations/${inv.id}/retry`);
                  router.push(`/app/investigations/${res.data.id}`);
                })}
              >
                Retry as new run
              </Button>
            ) : null}
            {["completed", "cancelled", "failed", "interrupted", "baseline_complete", "awaiting_repair_approval"].includes(inv.state) ? (
              <Button
                busy={busy === "share"}
                onClick={() => act("share", async () => {
                  await apiSend("POST", `/investigations/${inv.id}/publish`);
                  await navigator.clipboard.writeText(`${window.location.origin}/runs/${inv.id}`);
                  setShared(true);
                })}
              >
                {shared || inv.published_at ? "Share link copied" : "Share run"}
              </Button>
            ) : null}
            {canExport ? (
              <Button
                variant="primary"
                busy={busy === "export"}
                onClick={() => act("export", async () => {
                  const res = await apiSend<Artifact>("POST", `/investigations/${inv.id}/artifacts`, { kind: "reproduction_zip" });
                  router.push(`/app/reports/${res.data.id}`);
                })}
              >
                Export reproduction
              </Button>
            ) : null}
          </>
        }
      />
      {inv.scenario_label === "controlled" ? (
        <p className="mb-4 rounded-md border border-warn/40 bg-warn/5 px-3 py-2 text-sm">
          <span className="font-medium text-warn">Controlled test scenario.</span> Based on a reported failure pattern. This is not evidence that the historical defect still exists.
        </p>
      ) : null}
      {actionError ? <div className="mb-4"><ErrorNote error={actionError} /></div> : null}
      <nav aria-label="Investigation sections" className="mb-6 inline-flex gap-1 rounded-full bg-surface-sunken p-1">
        {tabs.map((t) => (
          <Link key={t.href} href={t.href} aria-current={path === t.href ? "page" : undefined} className={`rounded-full px-4 py-1.5 text-[13.5px] transition ${path === t.href ? "bg-surface font-medium text-text shadow-card" : "text-text-2 hover:text-text"}`}>
            {t.label}
          </Link>
        ))}
      </nav>
      {children(ctx)}
      <Confirm
        open={confirmCancel}
        title="Cancel this run?"
        body="Queued work stops immediately. A trial that is already running finishes its cleanup first, and its evidence is kept. Retrying later creates a new run."
        confirmLabel="Cancel run"
        danger
        busy={busy === "cancel"}
        onCancel={() => setConfirmCancel(false)}
        onConfirm={() => act("cancel", async () => {
          await apiSend("POST", `/investigations/${inv.id}/cancel`);
          setConfirmCancel(false);
        })}
      />
    </>
  );
}
