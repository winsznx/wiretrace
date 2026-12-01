"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import useSWR from "swr";
import { Button, Empty, ErrorNote, Field, LinkButton, Loading, PageHeader, Panel, inputCls } from "@/components/ui/primitives";
import { apiSend, fetcher, type ApiError } from "@/lib/api";
import type { Investigation, ServerRow } from "@/lib/types";

export default function NewInvestigationPage() {
  const router = useRouter();
  const servers = useSWR("/servers?limit=100", fetcher<ServerRow[]>);
  const [serverId, setServerId] = useState("");
  const [tool, setTool] = useState("");
  const [args, setArgs] = useState("{}");
  const [expectText, setExpectText] = useState("");
  const [expectError, setExpectError] = useState(false);
  const [mode, setMode] = useState("auto");
  const [maxPairs, setMaxPairs] = useState(24);
  const [trialSeconds, setTrialSeconds] = useState(120);
  const [readOnly, setReadOnly] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [argsError, setArgsError] = useState<string | undefined>();

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    let parsed: unknown;
    try {
      parsed = JSON.parse(args);
      if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) throw new Error("Arguments must be a JSON object");
      setArgsError(undefined);
    } catch (err) {
      setArgsError(err instanceof Error ? err.message : "Invalid JSON");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const probe = await apiSend<{ id: string }>("POST", "/probes", {
        server_id: serverId,
        tool,
        arguments: parsed,
        expected: { is_error: expectError, text_contains: expectText || null },
        protocol_mode: mode,
        read_only_confirmed: readOnly,
      });
      const inv = await apiSend<Investigation>("POST", "/investigations", { probe_id: probe.data.id, budget: { max_pairs: maxPairs, max_trial_seconds: trialSeconds } }, { idempotencyKey: `inv-${probe.data.id}` });
      router.push(`/app/investigations/${inv.data.id}`);
    } catch (err) {
      setError(err as ApiError);
      setBusy(false);
    }
  }

  const list = servers.data?.data ?? [];
  return (
    <>
      <PageHeader title="New investigation" description="Pick a saved server and one read-only tool call. You review the exact execution plan on the next screen before anything runs." crumbs={[{ href: "/app/investigations", label: "Investigations" }]} />
      {servers.isLoading ? <Loading label="Checking prerequisites…" /> : null}
      {servers.data && !list.length ? (
        <Empty action={<div className="flex gap-2"><LinkButton href="/app/servers/new" variant="primary">Import configuration</LinkButton><LinkButton href="/app/examples">Run an example</LinkButton></div>}>
          Select a server and a probe. You have no saved servers yet.
        </Empty>
      ) : null}
      {list.length ? (
        <form onSubmit={submit} className="grid max-w-3xl gap-5">
          <Panel title="Probe">
            <div className="grid gap-4">
              <Field label="Server" htmlFor="server">
                <select id="server" required className={inputCls} value={serverId} onChange={(e) => setServerId(e.target.value)}>
                  <option value="">Choose a server</option>
                  {list.map((s) => <option key={s.id} value={s.id}>{s.name}{s.origin === "curated" ? " (example)" : ""} · revision {s.revision?.revision}</option>)}
                </select>
              </Field>
              <Field label="Tool name" htmlFor="tool" hint="Exactly as the server lists it in tools/list.">
                <input id="tool" required className={inputCls + " font-mono"} value={tool} onChange={(e) => setTool(e.target.value)} placeholder="get_status" />
              </Field>
              <Field label="Arguments (JSON object)" htmlFor="args" error={argsError}>
                <textarea id="args" rows={4} className={inputCls + " font-mono"} value={args} onChange={(e) => setArgs(e.target.value)} />
              </Field>
              <Field label="Expected text in the result" htmlFor="expect" hint="Optional. A passing trial must contain this text. Leave empty to require only a non-error result.">
                <input id="expect" className={inputCls} value={expectText} onChange={(e) => setExpectText(e.target.value)} />
              </Field>
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={expectError} onChange={(e) => setExpectError(e.target.checked)} /> The tool is expected to return an error result</label>
              <Field label="Reference client protocol" htmlFor="mode">
                <select id="mode" className={inputCls + " max-w-xs"} value={mode} onChange={(e) => setMode(e.target.value)}>
                  <option value="auto">Negotiate (modern first, legacy fallback)</option>
                  <option value="legacy">Legacy initialize handshake</option>
                  <option value="2026-07-28">2026-07-28 only</option>
                </select>
              </Field>
            </div>
          </Panel>
          <Panel title="Budget and permission">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Paired trials" htmlFor="pairs" hint="Product default 24. Maximum 60.">
                <input id="pairs" type="number" min={2} max={60} className={inputCls} value={maxPairs} onChange={(e) => setMaxPairs(Number(e.target.value))} />
              </Field>
              <Field label="Seconds per trial" htmlFor="secs" hint="Default 120. Maximum 300.">
                <input id="secs" type="number" min={10} max={300} className={inputCls} value={trialSeconds} onChange={(e) => setTrialSeconds(Number(e.target.value))} />
              </Field>
            </div>
            <label className="mt-4 flex items-start gap-2 text-sm">
              <input type="checkbox" className="mt-1" checked={readOnly} onChange={(e) => setReadOnly(e.target.checked)} />
              <span>I confirm this tool call is read-only. Tool annotations are hints, not proof, so Wiretrace asks you.</span>
            </label>
          </Panel>
          {error ? <ErrorNote error={error} /> : null}
          <div><Button type="submit" variant="primary" busy={busy} disabled={!serverId || !tool || !readOnly}>Review and start</Button></div>
        </form>
      ) : null}
    </>
  );
}
