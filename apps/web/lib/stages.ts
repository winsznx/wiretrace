import type { TraceEvent } from "./types";

export const COMPARABLE = ["process_start", "transport_ready", "handshake", "list", "invoke", "response", "close"] as const;
export type Comparable = (typeof COMPARABLE)[number];
export type LaneStatus = "ok" | "error" | "incomplete" | "not_observed";

export const STAGE_LABEL: Record<Comparable, string> = {
  process_start: "Start",
  transport_ready: "Connect",
  handshake: "Handshake",
  list: "List tools",
  invoke: "Tool call",
  response: "Response",
  close: "Close",
};

export function comparableStage(stage: string): Comparable | null {
  if (stage === "legacy_initialize" || stage === "discovery") return "handshake";
  return (COMPARABLE as readonly string[]).includes(stage) ? (stage as Comparable) : null;
}

export type LaneCell = { stage: Comparable; status: LaneStatus; events: TraceEvent[] };

/** A client may try both protocol eras. The handshake succeeded if an accepted reply follows the last rejected one. */
function recovered(stage: Comparable, items: TraceEvent[]): boolean {
  if (stage !== "handshake") return false;
  const lastError = items.findLastIndex((e) => e.status === "error");
  return items.slice(lastError + 1).some((e) => e.direction === "s2c" && e.status === "ok");
}

/** Mirrors wiretrace_runner.compare: align by comparable stage, never by time or JSON-RPC id. */
export function lane(events: TraceEvent[]): LaneCell[] {
  const grouped = new Map<Comparable, TraceEvent[]>(COMPARABLE.map((s) => [s, []]));
  for (const e of events) {
    if (e.source === "server_log") continue;
    const s = comparableStage(e.stage);
    if (s) grouped.get(s)!.push(e);
  }
  const cells = COMPARABLE.map((stage): LaneCell => {
    const items = grouped.get(stage)!;
    if (!items.length) return { stage, status: "not_observed", events: [] };
    if (items.some((e) => e.status === "error") && !recovered(stage, items)) return { stage, status: "error", events: items };
    const requests = items.filter((e) => e.direction === "c2s" && e.method && e.jsonrpc_id != null).length;
    const responses = items.filter((e) => e.direction === "s2c" && e.method && e.summary.startsWith("response")).length;
    const incomplete = (stage === "handshake" || stage === "list") && requests > responses;
    return { stage, status: incomplete ? "incomplete" : "ok", events: items };
  });
  const invoke = cells[4]!;
  const response = cells[5]!;
  if (invoke.status === "ok" && response.status === "not_observed") cells[4] = { ...invoke, status: "incomplete" };
  return cells;
}

/** Earliest comparable stage where both sides were observed and differ, or one side never reached it. */
export function firstDivergence(ref: LaneCell[], kiro: LaneCell[]): Comparable | null {
  for (let i = 0; i < COMPARABLE.length - 1; i++) {
    const a = ref[i]!;
    const b = kiro[i]!;
    if (a.status === b.status) continue;
    return a.stage;
  }
  return null;
}
