"use client";

import Link from "next/link";
import { useState } from "react";
import useSWR from "swr";
import { Button, CopyText, ErrorNote, KeyValue, Loading, PageHeader, Panel, Status } from "@/components/ui/primitives";
import { useSession } from "@/components/session";
import { apiSend, fetcher } from "@/lib/api";
import { when } from "@/lib/format";

type Setup = {
  environment: string;
  runner_connected: boolean;
  message: string;
  kiro: { binary?: boolean; version?: string; authenticated?: boolean; detail?: string } | null;
  runner: { id: string; name: string; platform: string; versions: Record<string, string>; capabilities: Record<string, unknown>; last_seen_at: string } | null;
};
type Pairing = { pairing_token: string; expires_at: string; command: string };

export default function SetupPage() {
  const { session } = useSession();
  const { data, error, isLoading, mutate, isValidating } = useSWR("/setup/status", fetcher<Setup>, { refreshInterval: 5000 });
  const [pairing, setPairing] = useState<Pairing | null>(null);
  const [crewPairing, setCrewPairing] = useState<Pairing | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<unknown>(null);
  const s = data?.data;
  const hosted = session?.mode === "hosted";

  async function createToken(purpose: "runner" | "crew") {
    setBusy(purpose);
    setActionError(null);
    try {
      const res = await apiSend<Pairing>("POST", "/runners/pairing-tokens", { purpose });
      if (purpose === "runner") setPairing(res.data);
      else setCrewPairing(res.data);
    } catch (e) {
      setActionError(e);
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <PageHeader title="Setup" description="Connect the local runner, check the installed Kiro CLI and pair the Kiro Crew app." crumbs={[{ href: "/app", label: "Overview" }]} />
      {error ? <ErrorNote error={error} retry={() => mutate()} /> : null}
      {actionError ? <ErrorNote error={actionError} /> : null}
      <div className="grid gap-5 lg:grid-cols-2">
        <Panel title="Runner and Kiro CLI" actions={<Button variant="ghost" onClick={() => mutate()} busy={isValidating}>Check again</Button>}>
          {isLoading || !s ? (
            <Loading label="Checking runner and Kiro installation…" />
          ) : (
            <div className="space-y-4">
              <Status tone={s.runner_connected && s.kiro?.authenticated ? "pass" : s.runner_connected ? "warn" : "fail"}>{s.message}</Status>
              {s.runner ? (
                <KeyValue
                  items={[
                    ["Runner", s.runner.name],
                    ["Platform", <span key="p" className="font-mono text-[12.5px]">{s.runner.platform || String(s.runner.capabilities?.platform ?? "")}</span>],
                    ["Kiro CLI", s.kiro?.version ? <span key="k" className="font-mono text-[12.5px]">{s.kiro.version}</span> : "Not found"],
                    ["Signed in", s.kiro?.authenticated ? "Yes" : "No"],
                    ["MCP SDK", <span key="m" className="font-mono text-[12.5px]">{s.runner.versions?.mcp_sdk}</span>],
                    ["Last heartbeat", when(s.runner.last_seen_at)],
                  ]}
                />
              ) : null}
              {s.kiro && !s.kiro.authenticated && s.runner_connected ? (
                <div className="rounded-md border border-warn/40 bg-warn/5 p-3 text-sm">
                  <p>Sign in on the runner host, then check again. Wiretrace never falls back to a simulated Kiro result.</p>
                  <pre className="mt-2 font-mono text-[12.5px]">kiro-cli login</pre>
                </div>
              ) : null}
            </div>
          )}
        </Panel>
        {hosted ? (
          <Panel title="Hosted examples">
            <p className="text-sm text-muted">
              This hosted app runs approved, curated scenarios on a dedicated worker. Your guest workspace is isolated and deleted after 24 hours. To investigate your own MCP servers, run Wiretrace locally.
            </p>
            <Link className="mt-3 inline-block text-sm text-ref underline underline-offset-2" href="/docs/setup">
              Read installation guide
            </Link>
          </Panel>
        ) : (
          <Panel title="Pair the local runner">
            <ol className="list-decimal space-y-3 pl-5 text-sm">
              <li>
                Install the runner: <code className="font-mono text-[12.5px]">uv sync</code> in your Wiretrace checkout.
              </li>
              <li>
                Create a one-time pairing token. It expires after 10 minutes.
                <div className="mt-2">
                  <Button onClick={() => createToken("runner")} busy={busy === "runner"}>
                    Create pairing token
                  </Button>
                </div>
              </li>
              <li>
                Run this on the machine where Kiro CLI is installed and signed in:
                {pairing ? (
                  <div className="mt-2 space-y-1">
                    <pre className="overflow-x-auto rounded-md border border-line bg-surface-muted p-2.5 font-mono text-[12px]">uv run {pairing.command}</pre>
                    <CopyText value={`uv run ${pairing.command}`} label="runner command" display="Copy command" />
                    <p className="text-[12.5px] text-muted">Expires {when(pairing.expires_at)}. The token is shown once.</p>
                  </div>
                ) : (
                  <p className="mt-1 text-muted">The command appears after you create a token.</p>
                )}
              </li>
            </ol>
          </Panel>
        )}
        {!hosted ? (
          <Panel title="Pair the Kiro Crew app" className="lg:col-span-2">
            <p className="max-w-[72ch] text-sm text-muted">
              The Wiretrace Crew app reads redacted evidence and proposes experiments through this workspace. It cannot approve, apply or run anything. Paste this token into the Crew app settings.
            </p>
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <Button onClick={() => createToken("crew")} busy={busy === "crew"}>
                Create Crew pairing token
              </Button>
              {crewPairing ? <CopyText value={crewPairing.pairing_token} label="Crew pairing token" display={`${crewPairing.pairing_token.slice(0, 12)}…`} /> : null}
            </div>
          </Panel>
        ) : null}
      </div>
    </>
  );
}
