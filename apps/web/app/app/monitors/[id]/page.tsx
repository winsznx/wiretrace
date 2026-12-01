"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { use, useState } from "react";
import useSWR from "swr";
import { Button, Confirm, CopyText, ErrorNote, Field, KeyValue, Loading, PageHeader, Panel, Status, inputCls } from "@/components/ui/primitives";
import { apiSend, fetcher, type ApiError } from "@/lib/api";
import { when } from "@/lib/format";
import type { Monitor, MonitorRun } from "@/lib/types";

export default function MonitorPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const { data, error, mutate } = useSWR(`/monitors/${id}`, fetcher<Monitor & { runs: MonitorRun[] }>, { refreshInterval: 5000 });
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [bot, setBot] = useState("");
  if (error) return <ErrorNote error={error} />;
  if (!data) return <Loading label="Loading monitor…" />;
  const m = data.data;
  async function act(name: string, fn: () => Promise<unknown>) {
    setBusy(name);
    setErr(null);
    try {
      await fn();
      await mutate();
    } catch (x) {
      setErr(x as ApiError);
    } finally {
      setBusy(null);
    }
  }
  return (
    <>
      <PageHeader
        title={m.name}
        crumbs={[{ href: "/app/monitors", label: "Monitors" }]}
        description={m.status === "blocked" ? `Monitor paused: ${m.status_reason || "configuration or authorization changed"}.` : m.status === "active" ? "Waiting for the next scheduled check." : `Monitor ${m.status}.`}
        actions={
          <>
            <Button variant="primary" disabled={m.status !== "active"} busy={busy === "run"} onClick={() => act("run", () => apiSend("POST", `/monitors/${m.id}/run`, {}))}>Run now</Button>
            {m.status === "active" ? <Button busy={busy === "pause"} onClick={() => act("pause", () => apiSend("PATCH", `/monitors/${m.id}`, { status: "paused" }))}>Pause</Button> : null}
            {m.status === "paused" ? <Button busy={busy === "resume"} onClick={() => act("resume", () => apiSend("PATCH", `/monitors/${m.id}`, { status: "active" }))}>Resume</Button> : null}
            <Button variant="danger" onClick={() => setConfirm(true)}>Delete monitor</Button>
          </>
        }
      />
      {err ? <div className="mb-4"><ErrorNote error={err} /></div> : null}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px]">
        <Panel title="History">
          {m.runs.length ? (
            <ul className="divide-y divide-line">
              {m.runs.map((r) => (
                <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
                  <span>
                    {r.investigation_id ? <Link className="hover:underline" href={`/app/investigations/${r.investigation_id}`}>{when(r.created_at)}</Link> : when(r.created_at)}
                    <span className="block text-[12.5px] text-muted">triggered by {r.triggered_by} · <span className="font-mono">{r.trigger_instance}</span></span>
                  </span>
                  <Status tone={r.regression === "unchanged" ? "pass" : r.regression === "regressed" ? "fail" : r.regression ? "warn" : "muted"}>
                    {r.regression ? `Regression check complete: ${r.regression}` : r.status}
                  </Status>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted">No checks yet. Use Run now or link a Kiro Crew Bot.</p>
          )}
        </Panel>
        <div className="space-y-5">
          <Panel title="Baseline">
            <KeyValue
              items={[
                ["Expected outcome", m.expected.outcome],
                ["Schedule", `${m.schedule} (${m.timezone})`],
                ["Next check", when(m.next_due_at)],
                ["Last check", when(m.last_run_at)],
                ["Baseline run", <Link key="b" className="font-mono text-[12px] underline" href={`/app/investigations/${m.baseline_investigation_id}`}>{m.baseline_investigation_id.slice(0, 8)}</Link>],
              ]}
            />
          </Panel>
          <Panel title="Kiro Crew Bot">
            <p className="text-sm text-muted">A Crew Bot schedule calls <code className="font-mono text-[12px]">run_saved_probe</code> with this monitor ID and scope hash. Wiretrace only runs it while the Crew gateway is active, and rejects a scope hash that no longer matches.</p>
            <div className="mt-3 space-y-2">
              <CopyText value={m.id} label="monitor ID" display={`monitor ${m.id.slice(0, 8)}`} />
              <CopyText value={m.scope_hash} label="scope hash" display={`scope ${m.scope_hash.slice(0, 12)}`} />
            </div>
            <form className="mt-4 space-y-2" onSubmit={(e) => { e.preventDefault(); void act("bot", () => apiSend("PATCH", `/monitors/${m.id}`, { native_bot_id: bot })); }}>
              <Field label="Linked Bot" htmlFor="bot" hint={m.native_bot_id ? `Currently ${m.native_bot_id}` : "Not linked. The Crew app links it automatically on its first scheduled run."}>
                <input id="bot" className={inputCls} value={bot} onChange={(e) => setBot(e.target.value)} placeholder="Bot name from Kiro Crew" />
              </Field>
              <Button type="submit" disabled={!bot} busy={busy === "bot"}>Link Bot</Button>
            </form>
          </Panel>
        </div>
      </div>
      <Confirm open={confirm} danger title="Delete this monitor?" body="Future checks stop and the standing approval is revoked. Past results stay in their investigations." confirmLabel="Delete monitor" busy={busy === "del"} onCancel={() => setConfirm(false)} onConfirm={() => act("del", async () => { await apiSend("DELETE", `/monitors/${m.id}`); router.push("/app/monitors"); })} />
    </>
  );
}
