"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import useSWR from "swr";
import { Button, Confirm, ErrorNote, Field, KeyValue, LinkButton, Loading, PageHeader, Panel, Status, inputCls } from "@/components/ui/primitives";
import { apiSend, fetcher, type ApiError } from "@/lib/api";
import { when } from "@/lib/format";

type Settings = { workspace: { id: string; name: string; mode: string }; retention_hours: number; preferences: Record<string, unknown>; local_secret_names: string[]; message: string };
type RunnerRow = { id: string; name: string; platform: string; connected: boolean; last_seen_at: string; versions: Record<string, string> };

export default function SettingsPage() {
  const router = useRouter();
  const { data, error, isLoading, mutate } = useSWR("/settings", fetcher<Settings>);
  const runners = useSWR("/runners", fetcher<RunnerRow[]>);
  const [retention, setRetention] = useState<string>("");
  const [pairs, setPairs] = useState<string>("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [confirm, setConfirm] = useState<"revoke" | "delete" | null>(null);
  if (error) return <ErrorNote error={error} retry={() => mutate()} />;
  if (isLoading || !data) return <Loading label="Checking settings…" />;
  const s = data.data;
  async function act(name: string, fn: () => Promise<unknown>, done?: string) {
    setBusy(name);
    setErr(null);
    setMsg(null);
    try {
      await fn();
      if (done) setMsg(done);
      await mutate();
      await runners.mutate();
    } catch (x) {
      setErr(x as ApiError);
    } finally {
      setBusy(null);
      setConfirm(null);
    }
  }
  return (
    <>
      <PageHeader title="Settings" description="No credential values are stored here." />
      {msg ? <p role="status" className="mb-4 text-sm text-pass">{msg}</p> : null}
      {err ? <div className="mb-4"><ErrorNote error={err} title="Settings not saved" /></div> : null}
      <div className="grid gap-5 lg:grid-cols-2">
        <Panel title="Retention and budgets">
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); void act("save", () => apiSend("PATCH", "/settings", { retention_hours: retention ? Number(retention) : undefined, default_max_pairs: pairs ? Number(pairs) : undefined }), "Settings saved."); }}>
            <Field label="Keep evidence for (hours)" htmlFor="ret" hint={`Currently ${s.retention_hours} hours.${s.workspace.mode === "guest" ? " Guest workspaces keep data for at most 24 hours." : ""}`}>
              <input id="ret" type="number" min={1} className={inputCls + " max-w-40"} value={retention} onChange={(e) => setRetention(e.target.value)} placeholder={String(s.retention_hours)} />
            </Field>
            <Field label="Default paired trial budget" htmlFor="pairs" hint="Product default 24, maximum 60.">
              <input id="pairs" type="number" min={1} max={60} className={inputCls + " max-w-40"} value={pairs} onChange={(e) => setPairs(e.target.value)} placeholder={String(s.preferences.default_max_pairs ?? 24)} />
            </Field>
            <Button type="submit" variant="primary" busy={busy === "save"}>Save settings</Button>
          </form>
        </Panel>
        <Panel title="Local secret references">
          <p className="text-sm text-muted">Values live in <code className="font-mono text-[12px]">~/.wiretrace/secrets.json</code> (mode 600) on the runner host or in <code className="font-mono text-[12px]">WIRETRACE_SECRET_NAME</code> variables. Only names are shown.</p>
          {s.local_secret_names.length ? <ul className="mt-3 font-mono text-[12.5px]">{s.local_secret_names.map((n) => <li key={n}>{n}</li>)}</ul> : <p className="mt-3 text-sm">No local secrets stored.</p>}
        </Panel>
        <Panel title="Runners">
          {runners.data?.data.length ? (
            <ul className="space-y-3">
              {runners.data.data.map((r) => (
                <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                  <span>
                    {r.name} <Status tone={r.connected ? "pass" : "muted"}>{r.connected ? "connected" : "offline"}</Status>
                    <span className="block font-mono text-[11.5px] text-muted">{r.platform} · seen {when(r.last_seen_at)}</span>
                  </span>
                  <Button variant="danger" busy={busy === r.id} onClick={() => act(r.id, () => apiSend("DELETE", `/runners/${r.id}`), "Runner revoked.")}>Revoke</Button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted">No runners paired.</p>
          )}
        </Panel>
        <Panel title="Workspace">
          <KeyValue items={[["Workspace", s.workspace.name], ["Mode", s.workspace.mode], ["ID", <code key="i" className="font-mono text-[12px]">{s.workspace.id}</code>]]} />
          <div className="mt-4 flex flex-wrap gap-2">
            <LinkButton href="/api/v1/workspace/export">Export workspace</LinkButton>
            <Button onClick={() => setConfirm("revoke")}>Revoke all approvals</Button>
            <Button variant="danger" onClick={() => setConfirm("delete")}>Delete workspace</Button>
          </div>
        </Panel>
      </div>
      <Confirm open={confirm === "revoke"} title="Revoke every unused approval?" body="Pending approvals stop working and active monitors become blocked until you create them again from a fresh run." confirmLabel="Revoke approvals" busy={busy === "revoke"} onCancel={() => setConfirm(null)} onConfirm={() => act("revoke", () => apiSend("POST", "/settings/approvals/revoke"), "Approvals revoked.")} />
      <Confirm open={confirm === "delete"} danger title="Delete this workspace?" body="This permanently deletes servers, investigations, traces, reports and monitors in this workspace. Running investigations must be cancelled first." confirmLabel="Delete workspace" busy={busy === "delete"} onCancel={() => setConfirm(null)} onConfirm={() => act("delete", async () => { await apiSend("DELETE", "/workspace"); router.push("/"); })} />
    </>
  );
}
