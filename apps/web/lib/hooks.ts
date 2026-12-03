"use client";

import { useEffect, useState } from "react";
import useSWR from "swr";
import { fetcher } from "./api";
import { OUTCOME_LABEL, STATE_LABEL, TERMINAL_STATES, stagePlain } from "./format";
import type { InvestigationDetail } from "./types";

export type LiveEvent = { seq: number; type: string; message: string; at: string };

function describe(type: string, d: Record<string, unknown>): string {
  if (typeof d.message === "string") return d.message;
  switch (type) {
    case "run.state":
      return `${STATE_LABEL[String(d.to)] ?? String(d.to ?? "")}${d.reason ? `: ${String(d.reason).replace(/_/g, " ")}` : ""}`;
    case "trial.started":
      return `Pair ${Number(d.pair) + 1}: running the ${d.side === "kiro" ? "Kiro" : "reference"} probe…`;
    case "trial.finished":
      return `${d.side === "kiro" ? "Kiro" : "Reference client"} ${String(d.code) === "PASS" ? "passed" : String(d.code) === "FAIL" ? "failed" : "unresolved"}: ${String(d.reason ?? "")}`;
    case "divergence.detected":
      return `First difference found at ${stagePlain(String(d.stage))}.`;
    case "experiment.started":
      return `Experiment queued: ${String(d.label ?? "")}`;
    case "experiment.finished":
      return `Experiment ${String(d.outcome)}: ${String(d.label ?? "")}`;
    case "reduction.progress":
      return d.status ? `Reduction ${String(d.status)}: removed ${String(d.removed)} of ${String(d.original)}` : `Reduction step ${String(d.phase)}: ${String(d.outcome)}${d.cached ? " (cached)" : ""}`;
    case "repair.proposed":
      return `Repair proposed by ${String(d.proposed_by)}.`;
    case "repair.verified":
      return String(d.summary ?? `Repair ${d.verified ? "verified" : "not verified"}.`);
    case "approval.required":
      return `Approval required: ${String(d.type)}.`;
    case "artifact.ready":
      return "Reproduction package ready.";
    case "monitor.result":
      return `Regression check complete: ${String(d.regression)}.`;
    case "run.finished":
      return `Finished: ${OUTCOME_LABEL[String(d.outcome)] ?? String(d.outcome ?? "")}`;
    case "run.error":
      return String(d.message ?? "Runner error");
    default:
      return type;
  }
}

/** Investigation detail with a replayable SSE stream that revalidates on every persisted event. */
export function useInvestigation(id: string) {
  const swr = useSWR(`/investigations/${id}`, fetcher<InvestigationDetail>);
  const [events, setEvents] = useState<LiveEvent[]>([]);
  const [connection, setConnection] = useState<"connecting" | "open" | "reconnecting" | "closed">("connecting");
  const state = swr.data?.data.state;
  const terminal = state ? TERMINAL_STATES.has(state) : false;
  const { mutate } = swr;

  useEffect(() => {
    let source: EventSource | null = null;
    let closed = false;
    let lastSeq = 0;
    const open = () => {
      source = new EventSource(`/api/v1/investigations/${id}/events?after=${lastSeq}`);
      source.onopen = () => setConnection("open");
      source.onerror = () => {
        source?.close();
        if (closed) return;
        setConnection("reconnecting");
        setTimeout(open, 1500);
      };
      const handler = (ev: MessageEvent<string>) => {
        const data = JSON.parse(ev.data) as Record<string, unknown> & { seq: number; at: string };
        if (data.seq <= lastSeq) return;
        lastSeq = data.seq;
        setEvents((prev) => [...prev, { seq: data.seq, type: ev.type, message: describe(ev.type, data), at: data.at }].slice(-300));
        void mutate();
      };
      for (const t of ["run.state", "trial.started", "trial.finished", "trace.observed", "divergence.detected", "experiment.started", "experiment.finished", "reduction.progress", "repair.proposed", "repair.verified", "approval.required", "artifact.ready", "monitor.result", "run.finished", "run.error"]) {
        source.addEventListener(t, handler as EventListener);
      }
    };
    open();
    return () => {
      closed = true;
      source?.close();
      setConnection("closed");
    };
  }, [id, mutate]);

  return { ...swr, inv: swr.data?.data, events, connection: terminal && connection !== "open" ? "closed" : connection };
}
