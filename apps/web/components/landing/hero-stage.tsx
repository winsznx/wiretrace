import { Check, Clock3, X } from "lucide-react";
import Link from "next/link";
import { RECORDED } from "@/lib/recorded";

const STAGES = ["Start", "Connect", "Handshake", "List tools", "Call tool"];

function Lane({ name, tone, reached, failedAt }: { name: string; tone: "ref" | "kiro"; reached: number; failedAt?: number }) {
  const line = tone === "ref" ? "bg-ref-line" : "bg-kiro-line";
  return (
    <div className="grid grid-cols-[92px_1fr] items-center gap-3">
      <span className={`text-[12px] font-medium ${tone === "ref" ? "text-ref" : "text-kiro"}`}>{name}</span>
      <div className="relative flex items-center justify-between">
        <span aria-hidden className="absolute left-0 right-0 top-1/2 h-px -translate-y-1/2 border-t border-dashed border-line-strong" />
        <span aria-hidden className={`absolute left-0 top-1/2 h-[2px] -translate-y-1/2 rounded ${line}`} style={{ width: `${(reached / (STAGES.length - 1)) * 100}%` }} />
        {STAGES.map((s, i) => {
          const failed = failedAt === i;
          const done = i <= reached && !failed;
          return (
            <span
              key={s}
              title={s}
              className={`relative z-10 grid h-5 w-5 place-items-center rounded-full border-2 ${
                failed ? "border-fail bg-fail text-white" : done ? `border-transparent ${tone === "ref" ? "bg-ref-line" : "bg-kiro-line"} text-white` : "border-line-strong bg-surface"
              }`}
            >
              {failed ? <X size={11} strokeWidth={3} /> : done ? <Check size={11} strokeWidth={3} /> : null}
            </span>
          );
        })}
      </div>
    </div>
  );
}

/** Hero visual: a recorded comparison floating on a soft stage. All values come from a real run. */
export function HeroStage() {
  const r = RECORDED.hosted;
  return (
    <div className="mx-auto mt-14 grid max-w-6xl gap-5 px-5 md:grid-cols-[0.8fr_1.6fr]">
      <div className="relative hidden min-h-[380px] overflow-hidden rounded-[var(--radius-stage)] border border-line bg-gradient-to-br from-surface-muted to-surface-sunken md:block">
        <div className="absolute bottom-6 left-6 right-6 space-y-3">
          <div className="flex items-center gap-3 rounded-2xl border border-line bg-surface p-3.5 shadow-[var(--shadow-float)]">
            <span className="grid h-9 w-9 place-items-center rounded-xl bg-ref-soft text-ref"><Check size={17} strokeWidth={2.5} /></span>
            <span className="min-w-0 flex-1">
              <span className="block text-[13.5px] font-medium">Reference client passed</span>
              <span className="block text-[12px] text-muted">Official MCP SDK · {(r.referenceMs / 1000).toFixed(1)} s</span>
            </span>
          </div>
          <div className="flex items-center gap-3 rounded-2xl border border-line bg-surface p-3.5 shadow-[var(--shadow-float)]">
            <span className="grid h-9 w-9 place-items-center rounded-xl bg-fail-soft text-fail"><X size={17} strokeWidth={2.5} /></span>
            <span className="min-w-0 flex-1">
              <span className="block text-[13.5px] font-medium">Kiro stopped at startup</span>
              <span className="block text-[12px] text-muted">{r.kiro} · exit code 3</span>
            </span>
          </div>
        </div>
      </div>
      <div className="stage relative overflow-hidden rounded-[var(--radius-stage)] border border-line p-6 md:p-10">
        <div className="mx-auto max-w-[520px] rounded-[var(--radius-card)] border border-line bg-surface p-5 shadow-[var(--shadow-float)]">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-3">
              <span className="grid h-10 w-10 place-items-center rounded-full bg-surface-sunken text-[14px] font-semibold">S</span>
              <span>
                <span className="block text-[14.5px] font-semibold tracking-tight">status server</span>
                <span className="block text-[12px] text-muted">{r.scenario}</span>
              </span>
            </div>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-fail-soft px-2.5 py-1 text-[12px] font-medium text-fail">
              <X size={12} strokeWidth={3} /> Failure reproduced
            </span>
          </div>
          <div className="mt-5 rounded-2xl bg-surface-muted p-4">
            <div className="mb-3 grid grid-cols-[92px_1fr] gap-3 text-[10.5px] text-muted">
              <span />
              <span className="flex justify-between">{STAGES.map((s) => <span key={s}>{s}</span>)}</span>
            </div>
            <div className="space-y-4">
              <Lane name="Reference SDK" tone="ref" reached={4} />
              <Lane name="Kiro CLI" tone="kiro" reached={0} failedAt={1} />
            </div>
          </div>
          <div className="mt-4 grid grid-cols-3 gap-2 text-center">
            <div className="rounded-xl border border-line p-2.5">
              <p className="text-[18px] font-semibold tracking-tight">{r.pairs}</p>
              <p className="text-[11px] text-muted">runs agree</p>
            </div>
            <div className="rounded-xl border border-line p-2.5">
              <p className="text-[18px] font-semibold tracking-tight">Connect</p>
              <p className="text-[11px] text-muted">first difference</p>
            </div>
            <div className="rounded-xl border border-line p-2.5">
              <p className="text-[18px] font-semibold tracking-tight">0</p>
              <p className="text-[11px] text-muted">credits spent by Kiro</p>
            </div>
          </div>
          <div className="mt-4 flex items-center justify-between gap-3 rounded-xl bg-pass-soft px-3.5 py-2.5 text-[12.5px]">
            <span className="font-mono text-text">timeout {RECORDED.local.repairFrom} → {RECORDED.local.repairTo}</span>
            <span className="inline-flex items-center gap-1 font-medium text-pass"><Check size={13} strokeWidth={3} /> fix verified {RECORDED.local.verified}</span>
          </div>
        </div>
        <p className="mt-5 flex items-center justify-center gap-1.5 text-center text-[12px] text-text-2">
          <Clock3 size={13} aria-hidden />
          <span>
            Controlled test scenario, recorded on {r.kiro}, {r.date}.{" "}
            <Link href={`/runs/${r.runId}`} className="font-medium text-text underline underline-offset-4">Open the full run</Link>
          </span>
        </p>
      </div>
    </div>
  );
}
