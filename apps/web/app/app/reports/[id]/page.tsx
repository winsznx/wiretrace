"use client";

import { use, useState } from "react";
import useSWR from "swr";
import { Markdown } from "@/components/markdown";
import { CopyText, ErrorNote, KeyValue, LinkButton, Loading, PageHeader, Panel } from "@/components/ui/primitives";
import { fetcher } from "@/lib/api";
import { bytes, when } from "@/lib/format";
import type { Artifact } from "@/lib/types";

export default function ReportPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { data, error } = useSWR(`/artifacts/${id}`, fetcher<Artifact>);
  const [tab, setTab] = useState<"report" | "manifest">("report");
  if (error) return <ErrorNote error={error} />;
  if (!data) return <Loading label="Preparing sanitized evidence…" />;
  const a = data.data;
  const manifest = a.manifest as { files?: { path: string; size: number; sha256: string }[]; required_secrets?: string[]; reproduction_command?: string; minimality?: string } | null;
  const issue = a.report_md ?? "";
  return (
    <>
      <PageHeader
        title={`Reproduction ${a.id.slice(0, 8)}`}
        description="Reproduction package ready. Review before sharing."
        crumbs={[{ href: "/app/reports", label: "Reports" }, { href: `/app/investigations/${a.investigation_id}`, label: `Investigation ${a.investigation_id.slice(0, 8)}` }]}
        actions={
          <>
            <CopyText value={issue} label="GitHub issue text" display="Copy GitHub issue" />
            <LinkButton href={`/api/v1/artifacts/${a.id}/download`} variant="primary">Download reproduction ZIP</LinkButton>
          </>
        }
      />
      {a.status !== "ready" ? <ErrorNote error={new Error(a.error ?? `Export ${a.status}`)} title="Export blocked: potential secret detected." /> : null}
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_340px]">
        <Panel
          title={
            <span className="flex gap-3">
              <button onClick={() => setTab("report")} className={tab === "report" ? "text-text" : "text-muted"} aria-pressed={tab === "report"}>REPORT.md</button>
              <button onClick={() => setTab("manifest")} className={tab === "manifest" ? "text-text" : "text-muted"} aria-pressed={tab === "manifest"}>manifest.json</button>
            </span>
          }
        >
          {tab === "report" ? <Markdown source={issue} /> : <pre className="overflow-x-auto font-mono text-[12px]">{JSON.stringify(a.manifest, null, 2)}</pre>}
        </Panel>
        <div className="space-y-5">
          <Panel title="Package">
            <KeyValue
              items={[
                ["Size", bytes(a.size)],
                ["SHA-256", <code key="s" className="break-all font-mono text-[11px]">{a.sha256}</code>],
                ["Created", when(a.created_at)],
                ["Expires", when(a.expires_at)],
                ["Minimality", manifest?.minimality ?? "No reduction"],
                ["Local secrets needed", manifest?.required_secrets?.length ? manifest.required_secrets.join(", ") : "None"],
              ]}
            />
            {manifest?.reproduction_command ? <pre className="mt-3 overflow-x-auto rounded-md bg-surface-muted p-2 font-mono text-[11.5px]">{manifest.reproduction_command}</pre> : null}
          </Panel>
          <Panel title="Files">
            <ul className="space-y-1 font-mono text-[12px]">
              {manifest?.files?.map((f) => (
                <li key={f.path} className="flex justify-between gap-2"><span>{f.path}</span><span className="text-muted">{bytes(f.size)}</span></li>
              ))}
            </ul>
            <p className="mt-3 text-[12.5px] text-muted">The regression test is in <code className="font-mono">tests/regression.test.ts</code>. It runs the real reproduction through the Wiretrace CLI.</p>
          </Panel>
        </div>
      </div>
    </>
  );
}
