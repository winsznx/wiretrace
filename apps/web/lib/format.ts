export const OUTCOME_LABEL: Record<string, string> = {
  failure_reproduced: "Failure reproduced",
  both_passed: "Both clients passed",
  both_failed: "Both clients failed",
  client_divergence: "Client divergence",
  inconclusive: "Inconclusive",
  repair_verified: "Repair verified",
  repair_rejected: "Repair rejected",
  cancelled: "Cancelled",
  partial_evidence: "Partial evidence",
};

export const STATE_LABEL: Record<string, string> = {
  draft: "Draft",
  validating: "Validating",
  awaiting_approval: "Awaiting approval",
  queued: "Queued",
  baseline_running: "Running baseline",
  comparing: "Comparing",
  baseline_complete: "Baseline complete",
  investigating: "Running experiment",
  reducing: "Reducing",
  awaiting_repair_approval: "Repair review",
  verifying_repair: "Verifying repair",
  cancel_requested: "Cancelling",
  completed: "Completed",
  cancelled: "Cancelled",
  failed: "Failed",
  interrupted: "Interrupted",
  blocked: "Blocked",
};

export type Tone = "pass" | "fail" | "warn" | "muted" | "ref" | "kiro";

export function outcomeTone(outcome: string | null | undefined): Tone {
  switch (outcome) {
    case "both_passed":
    case "repair_verified":
      return "pass";
    case "failure_reproduced":
    case "both_failed":
    case "client_divergence":
      return "fail";
    case "inconclusive":
    case "partial_evidence":
      return "warn";
    default:
      return "muted";
  }
}

export function codeTone(code: string): Tone {
  return code === "PASS" ? "pass" : code === "FAIL" ? "fail" : code === "UNRESOLVED" ? "warn" : "muted";
}

export function shortId(id: string | null | undefined, n = 8): string {
  return id ? id.slice(0, n) : "";
}

export function when(iso: string | null | undefined): string {
  if (!iso) return "Not yet";
  const d = new Date(iso);
  return d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function ms(n: number | null | undefined): string {
  if (n == null) return "Not observed";
  if (n < 1000) return `${n} ms`;
  return `${(n / 1000).toFixed(n < 10000 ? 2 : 1)} s`;
}

export function bytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KiB`;
  return `${(n / 1024 / 1024).toFixed(1)} MiB`;
}

export const ACTIVE_STATES = new Set(["queued", "baseline_running", "comparing", "investigating", "reducing", "verifying_repair", "cancel_requested"]);
export const TERMINAL_STATES = new Set(["completed", "cancelled", "failed", "interrupted"]);

/** Plain names for engine stages, shared by every view. */
export const STAGE_PLAIN: Record<string, string> = {
  process_start: "Start",
  transport_ready: "Connect",
  handshake: "Handshake",
  legacy_initialize: "Handshake",
  discovery: "Handshake",
  list: "List tools",
  invoke: "Tool call",
  response: "Response",
  close: "Close",
  capability: "Other messages",
};

export const STAGE_STATUS_PLAIN: Record<string, string> = {
  ok: "got a reply",
  error: "failed",
  incomplete: "sent a request and got no reply",
  not_observed: "never got there",
};

export function stagePlain(stage: string | null | undefined): string {
  return stage ? STAGE_PLAIN[stage] ?? stage.replace(/_/g, " ") : "Not recorded";
}
