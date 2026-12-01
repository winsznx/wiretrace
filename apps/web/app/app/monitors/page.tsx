"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import useSWR from "swr";
import { Button, Empty, ErrorNote, Field, Loading, PageHeader, Panel, Status, inputCls } from "@/components/ui/primitives";
import { apiSend, fetcher, type ApiError } from "@/lib/api";
import { OUTCOME_LABEL, when } from "@/lib/format";
import type { Investigation, Monitor } from "@/lib/types";

export default function MonitorsPage() {
  const router = useRouter();
  const { data, error, isLoading, mutate } = useSWR("/monitors", fetcher<Monitor[]>);
  const runs = useSWR("/investigations?state=completed&limit=50", fetcher<Investigation[]>);
  const [baseline, setBaseline] = useState("");
  const [name, setName] = useState("");
  const [schedule, setSchedule] = useState("daily");
  const [tz, setTz] = useState(Intl.DateTimeFormat().resolvedOptions().timeZone);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<ApiError | null>(null);
  const eligible = (runs.data?.data ?? []).filter((i) => i.outcome && !["inconclusive", "cancelled"].includes(i.outcome));
  return (
    <>
      <PageHeader title="Monitors" description="Saved read-only probes repeated on a schedule, by you or by a Kiro Crew Bot. A changed configuration or revoked approval blocks the monitor; it never re-approves itself." />
      {error ? <ErrorNote error={error} retry={() => mutate()} /> : null}
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px]">
        <div>
          {isLoading ? <Loading label="Loading monitors…" /> : null}
          {data && !data.data.length ? <Empty>No regression monitors. Save an approved probe to create one.</Empty> : null}
          {data?.data.length ? (
            <ul className="divide-y divide-line rounded-lg border border-line bg-panel">
              {data.data.map((m) => (
                <li key={m.id} className="px-4 py-3">
                  <Link href={`/app/monitors/${m.id}`} className="font-medium hover:underline">{m.name}</Link>
                  <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-[13px] text-muted">
                    <Status tone={m.status === "active" ? "pass" : m.status === "blocked" ? "fail" : "warn"}>{m.status}</Status>
                    <span>{m.schedule} ({m.timezone})</span>
                    <span>last result: {m.last_outcome ?? "not run"}</span>
                    <span>next: {when(m.next_due_at)}</span>
                    <span>{m.native_bot_id ? `Crew Bot ${m.native_bot_id}` : "no Crew Bot linked"}</span>
                  </div>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
        <Panel title="Create monitor">
          <form
            className="space-y-4"
            onSubmit={async (e) => {
              e.preventDefault();
              setBusy(true);
              setErr(null);
              try {
                const res = await apiSend<Monitor>("POST", "/monitors", { baseline_investigation_id: baseline, name, schedule, timezone: tz });
                router.push(`/app/monitors/${res.data.id}`);
              } catch (x) {
                setErr(x as ApiError);
                setBusy(false);
              }
            }}
          >
            <Field label="Baseline investigation" htmlFor="base" hint="The expected result is this run's outcome and failure signature.">
              <select id="base" required className={inputCls} value={baseline} onChange={(e) => setBaseline(e.target.value)}>
                <option value="">Choose a completed run</option>
                {eligible.map((i) => <option key={i.id} value={i.id}>{i.scenario_id ?? i.server_name ?? i.id.slice(0, 8)} · {OUTCOME_LABEL[i.outcome!] ?? i.outcome}</option>)}
              </select>
            </Field>
            <Field label="Name" htmlFor="mname">
              <input id="mname" required className={inputCls} value={name} onChange={(e) => setName(e.target.value)} placeholder="Status server compatibility" />
            </Field>
            <Field label="Schedule" htmlFor="sched">
              <select id="sched" className={inputCls} value={schedule} onChange={(e) => setSchedule(e.target.value)}>
                <option value="daily">Daily</option>
                <option value="hourly">Hourly</option>
                <option value="every_900s">Every 15 minutes (demo)</option>
              </select>
            </Field>
            <Field label="Time zone" htmlFor="tz">
              <input id="tz" className={inputCls} value={tz} onChange={(e) => setTz(e.target.value)} />
            </Field>
            {err ? <ErrorNote error={err} /> : null}
            <Button type="submit" variant="primary" busy={busy} disabled={!baseline || !name}>Create monitor</Button>
          </form>
        </Panel>
      </div>
    </>
  );
}
