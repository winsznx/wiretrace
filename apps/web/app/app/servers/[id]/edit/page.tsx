"use client";

import { useRouter } from "next/navigation";
import { use } from "react";
import useSWR from "swr";
import { ServerForm } from "@/components/server-form";
import { ErrorNote, Loading, PageHeader } from "@/components/ui/primitives";
import { apiSend, fetcher } from "@/lib/api";
import type { ServerConfig, ServerRow } from "@/lib/types";

function toKiro(c: ServerConfig) {
  const entry: Record<string, unknown> = c.transport === "stdio" ? { command: c.command, args: c.args } : { url: c.url, headers: c.headers };
  if (Object.keys(c.env).length) entry.env = c.env;
  if (c.timeout) entry.timeout = c.timeout;
  if (c.cwd) entry.cwd = c.cwd;
  if (c.disabled_tools.length) entry.disabledTools = c.disabled_tools;
  if (c.auto_approve.length) entry.autoApprove = c.auto_approve;
  return JSON.stringify({ mcpServers: { [c.name]: { ...entry, ...c.extras } } }, null, 2);
}

export default function EditServerPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const { data, error } = useSWR(`/servers/${id}`, fetcher<ServerRow>);
  if (error) return <ErrorNote error={error} />;
  if (!data) return <Loading label="Loading server…" />;
  const s = data.data;
  if (!s.revision) return <ErrorNote error={new Error("This server has no revision to edit.")} />;
  return (
    <>
      <PageHeader title={`Edit ${s.name}`} description="Saving creates a new revision. Approvals and monitors bound to the old revision stop matching and must be reviewed again." crumbs={[{ href: "/app/servers", label: "Servers" }, { href: `/app/servers/${s.id}`, label: s.name }]} />
      <ServerForm
        initialJson={toKiro(s.revision.config)}
        initialEntry={s.name}
        submitLabel="Save server"
        onSubmit={async (body) => {
          await apiSend("PATCH", `/servers/${s.id}`, { ...body, expected_revision: s.revision!.revision });
          router.push(`/app/servers/${s.id}`);
        }}
      />
    </>
  );
}
