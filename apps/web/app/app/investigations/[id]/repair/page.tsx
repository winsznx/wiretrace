"use client";

import { use, useState } from "react";
import { InvestigationFrame } from "@/components/investigation-frame";
import { useSession } from "@/components/session";
import { Button, Empty, ErrorNote, Field, KeyValue, Panel, Status, inputCls } from "@/components/ui/primitives";
import { apiGet, apiSend, type ApiError } from "@/lib/api";
import type { InvestigationDetail, Repair } from "@/lib/types";

const REPAIR_STATUS: Record<string, { tone: "pass" | "fail" | "warn" | "muted"; label: string }> = {
  proposed: { tone: "muted", label: "Proposed, not tested" },
  verifying: { tone: "warn", label: "Verifying" },
  verified: { tone: "pass", label: "Repair verified" },
  unverified: { tone: "fail", label: "Repair not verified" },
  rejected: { tone: "muted", label: "Repair rejected" },
};

async function sha256Hex(buf: ArrayBuffer): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", buf);
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function Diff({ text }: { text: string }) {
  return (
    <pre className="overflow-x-auto rounded-md border border-line bg-surface-muted p-3 font-mono text-[12px] leading-relaxed">
      {text.split("\n").map((line, i) => (
        <span key={i} className={`block ${line.startsWith("+") && !line.startsWith("+++") ? "text-pass" : line.startsWith("-") && !line.startsWith("---") ? "text-fail" : "text-muted"}`}>
          {line.startsWith("+") && !line.startsWith("+++") ? <span className="sr-only">added: </span> : null}
          {line.startsWith("-") && !line.startsWith("---") ? <span className="sr-only">removed: </span> : null}
          {line || " "}
        </span>
      ))}
    </pre>
  );
}

function RepairCard({ inv, repair, refresh }: { inv: InvestigationDetail; repair: Repair; refresh: () => Promise<unknown> }) {
  const { session } = useSession();
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [filePath, setFilePath] = useState("");
  const [fileHash, setFileHash] = useState<string | null>(null);
  const status = REPAIR_STATUS[repair.status] ?? { tone: "muted" as const, label: repair.status };
  const canTest = inv.state === "awaiting_repair_approval" || inv.state === "baseline_complete";

  async function act(name: string, fn: () => Promise<unknown>) {
    setBusy(name);
    setError(null);
    try {
      await fn();
      await refresh();
    } catch (e) {
      setError(e as ApiError);
    } finally {
      setBusy(null);
    }
  }

  async function approveAndVerify() {
    const scopes = await apiGet<{ repair_test: string; version: number }>(`/investigations/${inv.id}/scopes?repair_id=${repair.id}`);
    const appr = await apiSend<{ id: string }>("POST", `/investigations/${inv.id}/approvals`, {
      type: "repair_test",
      scope_hash: scopes.data.repair_test,
      expected_version: scopes.data.version,
      decision: "approved",
      repair_id: repair.id,
    });
    await apiSend("POST", `/repairs/${repair.id}/verify`, { approval_id: appr.data.id });
  }

  async function approveAndApply() {
    if (!fileHash) throw new Error("Choose the file first");
    const q = new URLSearchParams({ repair_id: repair.id, file_path: filePath, file_hash: fileHash });
    const scopes = await apiGet<{ repair_apply: string; version: number }>(`/investigations/${inv.id}/scopes?${q}`);
    const appr = await apiSend<{ id: string }>("POST", `/investigations/${inv.id}/approvals`, {
      type: "repair_apply",
      scope_hash: scopes.data.repair_apply,
      expected_version: scopes.data.version,
      decision: "approved",
      repair_id: repair.id,
      file_path: filePath,
      file_hash: fileHash,
    });
    await apiSend("POST", `/repairs/${repair.id}/apply`, { approval_id: appr.data.id });
  }

  return (
    <Panel title={<span className="flex items-center gap-3">Proposed change <Status tone={status.tone}>{status.label}</Status></span>}>
      {error ? <div className="mb-3"><ErrorNote error={error} /></div> : null}
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="min-w-0 space-y-3">
          <Diff text={repair.diff} />
          <KeyValue
            items={[
              ["Proposed by", repair.proposed_by],
              ["Precondition", <code key="p" className="font-mono text-[11.5px]">{repair.original_hash.slice(0, 16)}</code>],
              ["Candidate", <code key="c" className="font-mono text-[11.5px]">{repair.candidate_hash.slice(0, 16)}</code>],
            ]}
          />
        </div>
        <div className="space-y-3 text-sm">
          <p>{repair.proposal.rationale}</p>
          {repair.proposal.evidence_for.length ? (
            <div>
              <p className="font-medium">Evidence for</p>
              <ul className="list-disc pl-5 text-muted">{repair.proposal.evidence_for.map((e) => <li key={e}>{e}</li>)}</ul>
            </div>
          ) : null}
          {repair.proposal.evidence_against.length ? (
            <div>
              <p className="font-medium">Evidence against</p>
              <ul className="list-disc pl-5 text-muted">{repair.proposal.evidence_against.map((e) => <li key={e}>{e}</li>)}</ul>
            </div>
          ) : null}
          {repair.proposal.risks.length ? (
            <div>
              <p className="font-medium">Risks</p>
              <ul className="list-disc pl-5 text-muted">{repair.proposal.risks.map((e) => <li key={e}>{e}</li>)}</ul>
            </div>
          ) : null}
          {repair.verification ? <p className={repair.verification.verified ? "text-pass" : "text-fail"}>{repair.verification.summary}</p> : null}
        </div>
      </div>
      {repair.status === "proposed" || repair.status === "unverified" ? (
        <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-4">
          <Button variant="primary" disabled={!canTest} busy={busy === "verify"} onClick={() => act("verify", approveAndVerify)}>
            Approve and verify
          </Button>
          <Button busy={busy === "reject"} onClick={() => act("reject", () => apiSend("POST", `/repairs/${repair.id}/reject`, { reason: "rejected in review" }))}>
            Reject change
          </Button>
          <p className="text-[13px] text-muted">Verification runs on disposable copies. Your original configuration is unchanged.</p>
        </div>
      ) : null}
      {repair.status === "verified" && session?.mode === "local" ? (
        <div className="mt-4 space-y-3 border-t border-line pt-4">
          <h3 className="text-sm font-semibold">Apply locally</h3>
          <p className="max-w-[72ch] text-[13px] text-muted">
            Applying is a separate approval bound to one file and its exact current contents. The runner refuses symlinks, writes a backup next to the file and replaces it atomically. If the file changes after you choose it, the apply is blocked.
          </p>
          {repair.apply_status === "applied" ? (
            <div className="space-y-2">
              <Status tone="pass">Applied to {repair.apply_details?.file_path}</Status>
              <Button busy={busy === "rollback"} onClick={() => act("rollback", () => apiSend("POST", `/repairs/${repair.id}/rollback`, {}))}>
                Roll back
              </Button>
            </div>
          ) : (
            <>
              <Field label="Absolute path of the mcp.json to change" htmlFor={`fp-${repair.id}`}>
                <input id={`fp-${repair.id}`} className={inputCls} value={filePath} onChange={(e) => setFilePath(e.target.value)} placeholder="/Users/you/project/.kiro/settings/mcp.json" />
              </Field>
              <Field label="Choose the same file so Wiretrace can bind its current contents" htmlFor={`ff-${repair.id}`} hint={fileHash ? <span className="font-mono text-[12px]">SHA-256 {fileHash.slice(0, 16)}…</span> : "The file is read in your browser only to compute its hash."}>
                <input
                  id={`ff-${repair.id}`}
                  type="file"
                  accept=".json,application/json"
                  className="text-sm"
                  onChange={async (e) => {
                    const f = e.target.files?.[0];
                    setFileHash(f ? await sha256Hex(await f.arrayBuffer()) : null);
                  }}
                />
              </Field>
              <Button variant="primary" disabled={!filePath.startsWith("/") || !fileHash} busy={busy === "apply"} onClick={() => act("apply", approveAndApply)}>
                Apply locally
              </Button>
              {repair.apply_status !== "not_applied" ? <p className="text-sm text-warn">{repair.apply_details?.message ?? repair.apply_status}</p> : null}
            </>
          )}
        </div>
      ) : null}
    </Panel>
  );
}

export default function RepairPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return (
    <InvestigationFrame id={id}>
      {({ inv, mutate }) => {
        if (!inv) return null;
        if (!inv.repairs.length) return <Empty>No repair supported by the evidence yet.</Empty>;
        return (
          <div className="space-y-5">
            {inv.repairs.map((r) => (
              <RepairCard key={r.id} inv={inv} repair={r} refresh={() => mutate()} />
            ))}
          </div>
        );
      }}
    </InvestigationFrame>
  );
}
