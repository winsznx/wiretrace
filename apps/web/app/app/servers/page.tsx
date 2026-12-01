"use client";

import Link from "next/link";
import { useState } from "react";
import useSWR from "swr";
import { Empty, ErrorNote, LinkButton, Loading, PageHeader, inputCls } from "@/components/ui/primitives";
import { useSession } from "@/components/session";
import { fetcher } from "@/lib/api";
import { when } from "@/lib/format";
import type { ServerRow } from "@/lib/types";

export default function ServersPage() {
  const { session } = useSession();
  const [q, setQ] = useState("");
  const [transport, setTransport] = useState("");
  const [archived, setArchived] = useState(false);
  const params = new URLSearchParams({ limit: "100" });
  if (q) params.set("q", q);
  if (transport) params.set("transport", transport);
  if (archived) params.set("include_archived", "true");
  const { data, error, isLoading, mutate } = useSWR(`/servers?${params}`, fetcher<ServerRow[]>);
  const hosted = session?.mode === "hosted";
  return (
    <>
      <PageHeader
        title="Servers"
        description={hosted ? "The hosted app only runs approved examples. Their servers appear here after you run one." : "Saved MCP server configurations. Each edit creates a new immutable revision."}
        actions={hosted ? <LinkButton href="/app/examples" variant="primary">Run an example</LinkButton> : <LinkButton href="/app/servers/new" variant="primary">Import configuration</LinkButton>}
      />
      <div className="mb-4 flex flex-wrap gap-3">
        <input className={inputCls + " max-w-xs"} placeholder="Search servers" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search servers" />
        <select className={inputCls + " max-w-40"} value={transport} onChange={(e) => setTransport(e.target.value)} aria-label="Filter by transport">
          <option value="">Any transport</option>
          <option value="stdio">stdio</option>
          <option value="http">HTTP</option>
        </select>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={archived} onChange={(e) => setArchived(e.target.checked)} /> Show archived</label>
      </div>
      {error ? <ErrorNote error={error} title="Could not load servers." retry={() => mutate()} /> : null}
      {isLoading ? <Loading label="Loading servers…" /> : null}
      {data && !data.data.length ? <Empty action={!hosted ? <LinkButton href="/app/servers/new">Add server</LinkButton> : undefined}>No servers added.</Empty> : null}
      {data && data.data.length ? (
        <table className="w-full rounded-lg border border-line bg-panel text-sm">
          <thead>
            <tr className="text-left text-muted">
              <th className="px-4 py-2 font-normal">Name</th>
              <th className="px-4 py-2 font-normal">Executable</th>
              <th className="hidden px-4 py-2 font-normal md:table-cell">Revision</th>
              <th className="hidden px-4 py-2 font-normal md:table-cell">Added</th>
            </tr>
          </thead>
          <tbody>
            {data.data.map((s) => (
              <tr key={s.id} className="border-t border-line">
                <td className="px-4 py-2.5">
                  <Link href={`/app/servers/${s.id}`} className="font-medium hover:underline">{s.name}</Link>
                  {s.origin === "curated" ? <span className="ml-2 text-[12px] text-warn">example</span> : null}
                  {s.archived ? <span className="ml-2 text-[12px] text-muted">archived</span> : null}
                </td>
                <td className="px-4 py-2.5 font-mono text-[12px] text-muted">{s.revision?.config.command ?? s.revision?.config.url}</td>
                <td className="hidden px-4 py-2.5 md:table-cell">{s.revision?.revision}</td>
                <td className="hidden px-4 py-2.5 text-muted md:table-cell">{when(s.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
    </>
  );
}
