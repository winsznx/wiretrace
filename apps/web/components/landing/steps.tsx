"use client";

import { useState } from "react";
import { RECORDED } from "@/lib/recorded";

const STEPS = [
  {
    title: "Run both clients",
    body: "The official MCP SDK and the real Kiro CLI each call the same read-only tool on a fresh copy of your server. Wiretrace records every message in both directions.",
    stat: RECORDED.hosted.pairs,
    statLabel: "repeated runs where Kiro stopped and the reference client passed",
  },
  {
    title: "Find the first difference",
    body: "Both recordings are lined up step by step: start, connect, handshake, list tools, call. The first step where they disagree is where you start looking.",
    stat: "Connect",
    statLabel: "Kiro gave up before the slow server answered; the reference client waited",
  },
  {
    title: "Shrink the failing setup",
    body: "With your approval, Wiretrace removes optional settings one group at a time and keeps only the removals that still cause the same failure.",
    stat: `${RECORDED.local.removed} of ${RECORDED.local.original}`,
    statLabel: `settings removed. Only "${RECORDED.local.kept}" was needed to cause the failure`,
  },
  {
    title: "Prove the fix",
    body: "A suggested change counts only when the original failure happens again and both clients pass with the change, in fresh runs, every time.",
    stat: RECORDED.local.verified,
    statLabel: `repaired runs where both clients passed after timeout ${RECORDED.local.repairFrom} → ${RECORDED.local.repairTo}`,
  },
];

export function Steps() {
  const [active, setActive] = useState(0);
  const step = STEPS[active]!;
  return (
    <div className="grid gap-4 rounded-[var(--radius-stage)] border border-line bg-surface-muted p-3 md:grid-cols-[1.1fr_1fr] md:p-5">
      <ol className="space-y-1.5" aria-label="How an investigation works">
        {STEPS.map((s, i) => {
          const on = i === active;
          return (
            <li key={s.title}>
              <button
                type="button"
                onClick={() => setActive(i)}
                onMouseEnter={() => setActive(i)}
                aria-current={on ? "step" : undefined}
                className={`flex w-full gap-4 rounded-2xl p-4 text-left transition-colors md:p-5 ${on ? "bg-primary text-primary-fg" : "hover:bg-surface"}`}
              >
                <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-xl font-mono text-[13px] ${on ? "bg-canvas text-text" : "border border-line bg-surface text-text-2"}`}>
                  0{i + 1}
                </span>
                <span>
                  <span className="block text-[17px] font-semibold tracking-[-0.015em]">{s.title}</span>
                  <span className={`mt-1 block text-[14px] leading-relaxed ${on ? "opacity-75" : "text-text-2"}`}>{s.body}</span>
                </span>
              </button>
            </li>
          );
        })}
      </ol>
      <div className="stage relative flex min-h-[320px] items-end overflow-hidden rounded-[var(--radius-card)] border border-line p-5">
        <div aria-live="polite" className="w-full rounded-2xl border border-white/40 bg-surface/70 p-6 text-center shadow-[var(--shadow-float)] backdrop-blur-md">
          <p className="text-[44px] font-semibold leading-none tracking-[-0.04em]">{step.stat}</p>
          <p className="mx-auto mt-3 max-w-[34ch] text-[14px] text-text-2">{step.statLabel}</p>
          <p className="mt-4 text-[11.5px] text-muted">Measured in a recorded run on {RECORDED.local.kiro}</p>
        </div>
      </div>
    </div>
  );
}
