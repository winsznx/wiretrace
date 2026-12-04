# Design: diagnostic engine

## Overview

```mermaid
flowchart LR
  P[ProbeSpec + ServerConfig] --> W1[Trial workspace A]
  P --> W2[Trial workspace B]
  W1 --> R[Reference SDK Client] --> O1[stdio observer] --> S1[server instance A]
  W2 --> K[kiro-cli chat --v3] --> O2[stdio observer] --> S2[server instance B]
  O1 --> N[normalize]
  O2 --> N
  K -- stream-json --> N
  N --> C[comparator] --> V[oracle verdict]
  V --> D[ddmin reducer]
  V --> X[repair verifier]
  V --> E[export builder]
```

## Components

### `observer` (stdio wrapper)

`python -m wiretrace_runner.observer --log <path> --trial <id> --side <side> -- <command> <args...>`

- Launches the target with argv, inherits a sanitized environment and the configured cwd.
- Two pump tasks copy client stdin to child stdin and child stdout to client stdout byte for byte.
- A line splitter on each copy parses newline-delimited JSON-RPC frames for logging only. Logging never blocks the pump; frames are written to the JSONL log with `seq`, `dir` (`c2s` or `s2c`), `mono_ns`, `utc`, `bytes`, `method`, `id`, `truncated` and the parsed message (bounded).
- stderr is drained to a bounded buffer and logged as `stderr` records.
- On stdin EOF the child gets EOF. On SIGTERM the observer terminates the child process group.
- The observer writes `process_start` and `process_exit` records.

### `reference` trial

Uses `mcp.Client(StdioServerParameters(command=python, args=[-m, observer, ..., --, cmd, args], env, cwd), mode=...)`. The SDK spawns the observer, which spawns the server. The reference client calls `list_tools()` then `call_tool(name, args)`. Exceptions are captured as structured errors.

### `kiro` trial

Creates a temporary workspace containing `.kiro/agents/wiretrace-probe.json`: one inline server entry whose `command` is the observer and whose args end with the real command, `includeMcpJson: false`, and only that server's tools. Runs Kiro CLI with argv, a sanitized env (HOME preserved so the stored login works, no target secrets), and parses `--output-format stream-json` lines. Records the CLI version from `kiro-cli --version`.

### Normalization

Every source maps to `TraceEvent(stage, source, direction, method, status, ...)`. Stages: `process_start, transport_ready, auth, legacy_initialize, discovery, capability, list, invoke, response, close`. `legacy_initialize` is `n/a` for modern sessions.

### Oracle

`classify_trial(events, probe) -> TrialResult(code, reason, signature)`. `oracle(candidate) -> TARGET_FAIL | PASS | OTHER_FAIL | UNRESOLVED` from repeated paired trials.

### Reducer

ddmin over removable atoms with a result cache keyed by `(candidate_hash, probe_hash, env_hash, versions)`. After ddmin, single-removal check, then a fresh confirmation run.

## Error handling

- Timeouts are bounded per trial (`timeout_ms`). On timeout the observer process group is killed and the trial records `timeout` at the last observed stage.
- A crash of the engine during an external call marks the trial `interrupted`. It is never replayed automatically.

## Testing strategy

- Unit: canonical hashing, redaction, signature equality, stage alignment, state transitions.
- Property (Hypothesis): reducer output is a subset of allowed atoms; reducer never accepts non-target results; redaction removes known secrets from arbitrary nested JSON; archive paths stay inside the bundle.
- Integration: real reference trials against the fixture servers; a real Kiro CLI trial that runs when `WIRETRACE_LIVE_KIRO=1` is set.
