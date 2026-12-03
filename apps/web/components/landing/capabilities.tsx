import { Check, FileArchive, FileCode2, FileText, Minus, Waypoints, X } from "lucide-react";
import { RECORDED } from "@/lib/recorded";

function Card({ icon, title, body, children, className = "" }: { icon: React.ReactNode; title: string; body: string; children: React.ReactNode; className?: string }) {
  return (
    <article className={`flex flex-col rounded-[var(--radius-card)] border border-line bg-surface p-6 shadow-card ${className}`}>
      <span aria-hidden className="grid h-10 w-10 place-items-center rounded-xl bg-surface-sunken text-text">{icon}</span>
      <h3 className="mt-5 text-[18px] font-semibold tracking-[-0.015em]">{title}</h3>
      <p className="mt-1.5 text-[14px] leading-relaxed text-text-2">{body}</p>
      <div className="mt-6 flex-1">{children}</div>
    </article>
  );
}

const MESSAGES = [
  ["client", "server/discover", "ok"],
  ["server", "server/discover", "ok"],
  ["client", "tools/list", "ok"],
  ["server", "tools/list", "ok"],
  ["client", "tools/call get_status", "ok"],
] as const;

const SETTINGS = [
  { name: "LOG_LEVEL=debug", kept: false },
  { name: "FIXTURE_REGION=eu-west-1", kept: false },
  { name: "CACHE_DIR=/tmp/wiretrace-cache", kept: false },
  { name: "--label slow-start", kept: false },
  { name: `timeout: ${RECORDED.local.repairFrom}`, kept: true },
];

export function Capabilities() {
  return (
    <div className="grid gap-5 md:grid-cols-3">
      <Card icon={<Waypoints size={19} />} title="Every message, both clients" body="See exactly what each client sent and what the server answered. Steps that never happened are shown as missing, not guessed.">
        <ul className="space-y-1.5 rounded-2xl bg-surface-muted p-3 font-mono text-[11.5px]">
          {MESSAGES.map(([who, method], i) => (
            <li key={i} className="flex items-center gap-2">
              <span className={`w-12 shrink-0 ${who === "client" ? "text-ref" : "text-kiro"}`}>{who}</span>
              <span className="truncate text-text">{method}</span>
              <Check size={12} className="ml-auto shrink-0 text-pass" aria-label="answered" />
            </li>
          ))}
        </ul>
      </Card>
      <Card icon={<Minus size={19} />} title="Only what causes the failure" body="Settings that do not matter are removed and retested. What is left is the smallest setup that still fails the same way.">
        <ul className="space-y-1.5 rounded-2xl bg-surface-muted p-3 font-mono text-[11.5px]">
          {SETTINGS.map((s) => (
            <li key={s.name} className={`flex items-center gap-2 rounded-lg px-2 py-1 ${s.kept ? "bg-surface text-text shadow-card" : "text-muted line-through"}`}>
              {s.kept ? <Check size={12} className="text-pass" aria-label="kept" /> : <X size={12} aria-label="removed" />}
              {s.name}
            </li>
          ))}
        </ul>
      </Card>
      <Card icon={<Check size={19} />} title="A fix you can trust" body="You review the exact change. Wiretrace tests it on throwaway copies and reports it as verified only after repeated passes.">
        <div className="rounded-2xl bg-surface-muted p-3 font-mono text-[11.5px]">
          <p className="rounded-md bg-fail-soft px-2 py-1 text-fail">- &quot;timeout&quot;: {RECORDED.local.repairFrom}</p>
          <p className="mt-1 rounded-md bg-pass-soft px-2 py-1 text-pass">+ &quot;timeout&quot;: {RECORDED.local.repairTo}</p>
          <p className="mt-3 flex items-center gap-1.5 font-sans text-[12.5px] font-medium text-pass">
            <Check size={13} strokeWidth={3} /> Verified in {RECORDED.local.verified} repeated checks
          </p>
        </div>
      </Card>
      <Card
        className="md:col-span-3"
        icon={<FileArchive size={19} />}
        title="A bug report another developer can run"
        body="Export a package with a readable report, the recorded messages from both clients, a script that reruns the test, and a regression test. Every file carries a checksum, and credentials never leave your machine."
      >
        <div className="grid gap-2 sm:grid-cols-4">
          {[
            [<FileText key="a" size={15} />, "REPORT.md", "What failed, where, and how to see it"],
            [<Waypoints key="b" size={15} />, "kiro-trace.jsonl", "Recorded messages, secrets removed"],
            [<FileCode2 key="c" size={15} />, "reproduce.sh", "Reruns the same test, same checks"],
            [<Check key="d" size={15} />, "regression.test.ts", "Fails in CI if the bug returns"],
          ].map(([icon, name, desc]) => (
            <div key={String(name)} className="rounded-2xl border border-line bg-surface-muted p-3.5">
              <span className="flex items-center gap-2 font-mono text-[12px] font-medium text-text">{icon}{name}</span>
              <span className="mt-1 block text-[12.5px] text-text-2">{desc}</span>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
