"use client";

import { useRouter } from "next/navigation";
import { use, useState } from "react";
import useSWR from "swr";
import { Button, Confirm, ErrorNote, KeyValue, LinkButton, Loading, PageHeader, Panel } from "@/components/ui/primitives";
import { apiSend, fetcher, type ApiError } from "@/lib/api";
import { when } from "@/lib/format";
import type { ServerRow } from "@/lib/types";

type Detail = ServerRow & { revisions: { id: string; revision: number; config_hash: string }[]; probes: { id: string; spec: { tool: string; arguments: unknown }; created_at: string }[]; atoms: { id: string; label: string }[] };

export default function ServerPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const { data, error, isLoading, mutate } = useSWR(`/servers/${id}`, fetcher<Detail>);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<ApiError | null>(null);
  if (error) return <ErrorNote error={error} retry={() => mutate()} />;
  if (isLoading || !data) return <Loading label="Loading server…" />;
  const s = data.data;
  const cfg = s.revision?.config;

  async function act(name: string, fn: () => Promise<void>) {
    setBusy(name);
    setActionError(null);
    try {
      await fn();
    } catch (e) {
      setActionError(e as ApiError);
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <PageHeader
        title={s.name}
        description={s.description || undefined}
        crumbs={[{ href: "/app/servers", label: "Servers" }]}
        actions={
          <>
            {s.origin !== "curated" ? <LinkButton href={`/app/servers/${s.id}/edit`}>Edit</LinkButton> : null}
            {s.origin !== "curated" ? <Button busy={busy === "dup"} onClick={() => act("dup", async () => { const r = await apiSend<ServerRow>("POST", `/servers/${s.id}/duplicate`); router.push(`/app/servers/${r.data.id}`); })}>Duplicate</Button> : null}
            <Button busy={busy === "arch"} onClick={() => act("arch", async () => { await apiSend("POST", `/servers/${s.id}/archive`); await mutate(); })}>{s.archived ? "Restore" : "Archive"}</Button>
            <Button variant="danger" onClick={() => setConfirm(true)}>Delete</Button>
            <LinkButton href="/app/investigations/new" variant="primary">New investigation</LinkButton>
          </>
        }
      />
      {actionError ? <div className="mb-4"><ErrorNote error={actionError} /></div> : null}
      <div className="grid gap-5 lg:grid-cols-2">
        <Panel title={`Revision ${s.revision?.revision ?? ""}`}>
          {cfg ? (
            <>
              <KeyValue
                items={[
                  ["Transport", cfg.transport],
                  ["Command", <code key="c" className="font-mono text-[12.5px]">{cfg.command} {cfg.args.join(" ")}</code>],
                  ["Environment", Object.keys(cfg.env).length ? <code key="e" className="font-mono text-[12px]">{Object.entries(cfg.env).map(([k, v]) => `${k}=${v}`).join("  ")}</code> : "None"],
                  ["Timeout", cfg.timeout ? `${cfg.timeout} ms` : "Not set"],
                  ["Config hash", <code key="h" className="font-mono text-[11.5px]">{s.revision?.config_hash}</code>],
                ]}
              />
              {s.revision?.warnings.length ? <ul className="mt-3 list-disc pl-5 text-[13px] text-warn">{s.revision.warnings.map((w) => <li key={w}>{w}</li>)}</ul> : null}
            </>
          ) : null}
        </Panel>
        <Panel title="Reducible elements">
          {data.data.atoms.length ? (
            <ul className="space-y-1 font-mono text-[12.5px]">{data.data.atoms.map((a) => <li key={a.id}>{a.label}</li>)}</ul>
          ) : (
            <p className="text-sm text-muted">No optional elements. Mark optional arguments when you edit the server.</p>
          )}
        </Panel>
        <Panel title="Probes">
          {data.data.probes.length ? (
            <ul className="space-y-1.5 text-sm">{data.data.probes.map((p) => <li key={p.id}><code className="font-mono text-[12.5px]">{p.spec.tool}({JSON.stringify(p.spec.arguments)})</code> <span className="text-muted">· {when(p.created_at)}</span></li>)}</ul>
          ) : (
            <p className="text-sm text-muted">No probes yet. Create one from New investigation.</p>
          )}
        </Panel>
        <Panel title="Revisions">
          <ul className="space-y-1 text-sm">{data.data.revisions.map((r) => <li key={r.id}>Revision {r.revision} · <code className="font-mono text-[11.5px] text-muted">{r.config_hash.slice(0, 16)}</code></li>)}</ul>
        </Panel>
      </div>
      <Confirm
        open={confirm}
        danger
        title={`Delete ${s.name}?`}
        body="This removes the server, its revisions and probes from this workspace. Servers referenced by investigations cannot be deleted; archive them instead."
        confirmLabel="Delete server"
        busy={busy === "del"}
        onCancel={() => setConfirm(false)}
        onConfirm={() => act("del", async () => { await apiSend("DELETE", `/servers/${s.id}`); router.push("/app/servers"); })}
      />
    </>
  );
}
