"use client";

import { COMPARABLE, STAGE_LABEL, type Comparable, type LaneCell, type LaneStatus } from "@/lib/stages";

const STATUS_WORD: Record<LaneStatus, string> = { ok: "observed", error: "failed", incomplete: "no reply", not_observed: "not observed" };

function Node({ status, color }: { status: LaneStatus; color: string }) {
  if (status === "not_observed") return <circle r="5" fill="var(--canvas)" stroke="var(--line-strong)" strokeWidth="1.5" strokeDasharray="2 2" />;
  if (status === "error")
    return (
      <g stroke="var(--fail)" strokeWidth="2.4" strokeLinecap="round">
        <line x1="-5" y1="-5" x2="5" y2="5" />
        <line x1="5" y1="-5" x2="-5" y2="5" />
      </g>
    );
  if (status === "incomplete") return <circle r="5.5" fill="var(--canvas)" stroke="var(--warn)" strokeWidth="2" />;
  return <circle r="5.5" fill={color} />;
}

/**
 * Two lanes, one per client, aligned by protocol stage. The vertical marker is the first
 * comparable stage where the observed traces differ.
 */
export function LaneTrace({
  reference,
  kiro,
  divergence,
  onSelect,
  selected,
  caption,
}: {
  reference: LaneCell[];
  kiro: LaneCell[];
  divergence: Comparable | null;
  onSelect?: (side: "reference" | "kiro", stage: Comparable) => void;
  selected?: { side: string; stage: string } | null;
  caption?: string;
}) {
  const W = 960;
  const left = 120;
  const step = (W - left - 30) / (COMPARABLE.length - 1);
  const x = (i: number) => left + i * step;
  const lanes: { side: "reference" | "kiro"; label: string; cells: LaneCell[]; y: number; color: string }[] = [
    { side: "reference", label: "Reference SDK", cells: reference, y: 62, color: "var(--ref)" },
    { side: "kiro", label: "Kiro CLI", cells: kiro, y: 128, color: "var(--kiro)" },
  ];
  const divIndex = divergence ? COMPARABLE.indexOf(divergence) : -1;
  const description = lanes
    .map((l) => `${l.label}: ${l.cells.map((c) => `${STAGE_LABEL[c.stage]} ${STATUS_WORD[c.status]}`).join(", ")}`)
    .join(". ");
  return (
    <figure className="w-full">
      <svg viewBox={`0 0 ${W} 170`} className="h-auto w-full" role="img" aria-label={`${description}.${divergence ? ` First divergence at ${STAGE_LABEL[divergence]}.` : " No divergence."}`}>
        {COMPARABLE.map((s, i) => (
          <g key={s}>
            <line x1={x(i)} x2={x(i)} y1={36} y2={150} stroke="var(--line)" strokeWidth="1" />
            <text x={x(i)} y={22} textAnchor="middle" fontSize="12" fill="var(--text-3)" fontFamily="var(--font-sans)">
              {STAGE_LABEL[s]}
            </text>
          </g>
        ))}
        {divIndex >= 0 ? (
          <g>
            <rect x={x(divIndex) - 22} y={34} width={44} height={118} rx="6" fill="var(--fail)" opacity="0.1" />
            <line x1={x(divIndex)} x2={x(divIndex)} y1={34} y2={152} stroke="var(--fail)" strokeWidth="1.5" strokeDasharray="4 3" />
            <text x={x(divIndex)} y={166} textAnchor="middle" fontSize="11.5" fill="var(--fail)" fontFamily="var(--font-sans)" fontWeight="600">
              first divergence
            </text>
          </g>
        ) : null}
        {lanes.map((l) => {
          const lastObserved = l.cells.reduce((acc, c, i) => (c.status !== "not_observed" ? i : acc), -1);
          return (
            <g key={l.side}>
              <text x={8} y={l.y + 4} fontSize="13" fill={l.color} fontFamily="var(--font-sans)" fontWeight="600">
                {l.label}
              </text>
              {lastObserved > 0 ? <line x1={x(0)} x2={x(lastObserved)} y1={l.y} y2={l.y} stroke={l.color} strokeWidth="2.5" strokeLinecap="round" opacity="0.8" /> : null}
              {lastObserved < COMPARABLE.length - 1 ? (
                <line x1={x(Math.max(lastObserved, 0))} x2={x(COMPARABLE.length - 1)} y1={l.y} y2={l.y} stroke="var(--line-strong)" strokeWidth="1.5" strokeDasharray="3 4" />
              ) : null}
              {l.cells.map((c, i) => {
                const isSel = selected?.side === l.side && selected.stage === c.stage;
                return (
                  <g key={c.stage} transform={`translate(${x(i)} ${l.y})`}>
                    {isSel ? <circle r="11" fill="none" stroke="var(--focus)" strokeWidth="1.5" /> : null}
                    <Node status={c.status} color={l.color} />
                    {onSelect && c.events.length ? (
                      <circle
                        r="14"
                        fill="transparent"
                        className="cursor-pointer"
                        tabIndex={0}
                        role="button"
                        aria-label={`${l.label} ${STAGE_LABEL[c.stage]}: ${STATUS_WORD[c.status]}, ${c.events.length} events`}
                        onClick={() => onSelect(l.side, c.stage)}
                        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && onSelect(l.side, c.stage)}
                      />
                    ) : null}
                  </g>
                );
              })}
            </g>
          );
        })}
      </svg>
      <figcaption className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-[12.5px] text-muted">
        <span className="inline-flex items-center gap-1.5"><svg width="10" height="10" aria-hidden><circle cx="5" cy="5" r="4.5" fill="var(--ref)" /></svg>observed</span>
        <span className="inline-flex items-center gap-1.5"><svg width="12" height="12" aria-hidden><g stroke="var(--fail)" strokeWidth="2"><line x1="2" y1="2" x2="10" y2="10" /><line x1="10" y1="2" x2="2" y2="10" /></g></svg>failed</span>
        <span className="inline-flex items-center gap-1.5"><svg width="12" height="12" aria-hidden><circle cx="6" cy="6" r="4.5" fill="none" stroke="var(--warn)" strokeWidth="2" /></svg>request without reply</span>
        <span className="inline-flex items-center gap-1.5"><svg width="12" height="12" aria-hidden><circle cx="6" cy="6" r="4.5" fill="none" stroke="var(--line-strong)" strokeWidth="1.5" strokeDasharray="2 2" /></svg>not observed</span>
        {caption ? <span className="ml-auto">{caption}</span> : null}
      </figcaption>
    </figure>
  );
}
