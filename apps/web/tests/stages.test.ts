import fc from "fast-check";
import { describe, expect, test } from "vitest";
import { COMPARABLE, firstDivergence, lane } from "../lib/stages";
import type { TraceEvent } from "../lib/types";

const stages = ["process_start", "transport_ready", "legacy_initialize", "discovery", "list", "invoke", "response", "close", "capability"];

const eventArb = fc.record({
  stage: fc.constantFrom(...stages),
  status: fc.constantFrom("ok", "error", "info"),
  direction: fc.constantFrom("c2s", "s2c", "local"),
  source: fc.constantFrom("stdio_observer", "derived", "server_log", "kiro_cli"),
  method: fc.option(fc.constantFrom("initialize", "tools/list", "tools/call"), { nil: null }),
  jsonrpc_id: fc.option(fc.constantFrom("1", "2"), { nil: null }),
  summary: fc.constantFrom("client sent x", "response to x", "started"),
});

function toEvents(raw: unknown[]): TraceEvent[] {
  return raw.map((r, i) => ({ ...(r as object), id: i, trial_id: "t", seq: i + 1, side: "reference", mono_ns: i, utc: "", bytes: 0, truncated: false, observed: true, payload: null }) as TraceEvent);
}

describe("lane alignment", () => {
  test("always yields one cell per comparable stage, in order", () => {
    fc.assert(
      fc.property(fc.array(eventArb, { maxLength: 40 }), (raw) => {
        const cells = lane(toEvents(raw));
        expect(cells.map((c) => c.stage)).toEqual([...COMPARABLE]);
      }),
      { numRuns: 300, seed: 7 },
    );
  });

  test("server logs never change a lane", () => {
    fc.assert(
      fc.property(fc.array(eventArb, { maxLength: 30 }), (raw) => {
        const events = toEvents(raw);
        const withoutLogs = events.filter((e) => e.source !== "server_log");
        expect(lane(events).map((c) => c.status)).toEqual(lane(withoutLogs).map((c) => c.status));
      }),
      { numRuns: 300, seed: 11 },
    );
  });

  test("identical traces never diverge", () => {
    fc.assert(
      fc.property(fc.array(eventArb, { maxLength: 30 }), (raw) => {
        const cells = lane(toEvents(raw));
        expect(firstDivergence(cells, cells)).toBeNull();
      }),
      { numRuns: 300, seed: 13 },
    );
  });

  test("a handshake that recovers after a rejected fallback is ok", () => {
    const reply = (stage: string, status: string) => ({ stage, status, direction: "s2c", source: "stdio_observer", method: "x", jsonrpc_id: "1", summary: "response to x" });
    const handshake = (raw: unknown[]) => lane(toEvents(raw)).find((c) => c.stage === "handshake")!.status;
    expect(handshake([reply("legacy_initialize", "error"), reply("discovery", "ok")])).toBe("ok");
    expect(handshake([reply("discovery", "ok"), reply("legacy_initialize", "error")])).toBe("error");
  });
});
