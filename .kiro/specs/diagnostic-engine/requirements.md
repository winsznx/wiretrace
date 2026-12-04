# Requirements: diagnostic engine

## Introduction

The diagnostic engine runs one approved, read-only MCP probe through two real clients, the official MCP Python SDK and the installed Kiro CLI, records what each client did on the wire, and turns those observations into a verdict that can be repeated, reduced, repaired and exported.

## Requirement 1: observed trials

**User story:** As an MCP integration developer, I want each client run to produce wire-level evidence, so that a comparison is based on what happened rather than on what a model said.

1. WHEN a trial launches a stdio server THE engine SHALL wrap it with the byte-transparent observer and record every JSON-RPC frame in both directions with monotonic and UTC timestamps.
2. THE observer SHALL relay stdin and stdout bytes unmodified and SHALL never write to the protocol stdout itself.
3. WHEN a frame exceeds 1 MiB THE observer SHALL record a truncated excerpt and set `truncated=true`.
4. WHEN the trial ends THE engine SHALL record process exit status and redacted stderr.
5. IF the observer log is missing or incomplete THEN the trial SHALL be marked `partial` and missing stages SHALL be `not_observed`.

## Requirement 2: reference client

1. THE reference trial SHALL use the official MCP SDK `Client` in the selected protocol mode (`auto`, `legacy` or a modern revision).
2. THE reference trial SHALL record the negotiated protocol version, server info and capabilities.
3. THE reference trial SHALL list tools and call only the approved tool with the approved arguments.

## Requirement 3: Kiro CLI trial

1. THE Kiro trial SHALL run `kiro-cli chat --v3 --no-interactive --output-format stream-json --require-mcp-startup --trust-tools=@<server>/<tool>` in a fresh workspace, with a per-trial agent file that loads only the approved server (`includeMcpJson: false`).
2. THE Kiro trial SHALL never pass `--trust-all-tools`.
3. WHEN Kiro CLI exits with code 3 THE engine SHALL classify the trial as an MCP startup failure observed at the `transport_ready` or `legacy_initialize` stage, using observer frames to decide which.
4. WHEN Kiro CLI exits with code 4 THE engine SHALL classify the trial as `UNRESOLVED` and record that the agent was unavailable.
5. WHEN no `tools/call` for the approved tool is observed THE engine SHALL classify the trial as `UNRESOLVED` with reason `client_not_invoked`, never as a server failure.
6. WHEN the observed call arguments differ from the approved arguments THE engine SHALL classify the trial as `UNRESOLVED` with reason `probe_mismatch`.

## Requirement 4: comparison and oracle

1. THE comparator SHALL align the two traces by normalized stage, never by timestamp or JSON-RPC id.
2. THE comparator SHALL report the earliest stage where both sides were observed and differ.
3. A trial result SHALL be `PASS` only when the approved tool call and a response meeting the expected semantics were observed.
4. A trial result SHALL be `FAIL` only with positive evidence of failure.
5. A failure signature SHALL be the canonical tuple `(side, stage, operation, failure_class, error_pattern, protocol_era, probe_fingerprint)`.
6. A baseline SHALL be stable only when every repetition agrees. Any disagreement SHALL mark it `unstable`.

## Requirement 5: reduction

1. THE reducer SHALL only remove atoms declared removable by the allowlist.
2. THE reducer SHALL accept a candidate only when the oracle returns `TARGET_FAIL` with the exact target signature and the reference side passes.
3. THE reducer SHALL never treat `UNRESOLVED` or `OTHER_FAIL` as preserving the failure.
4. WHEN every remaining single removal has been tested and none preserves the failure THE result SHALL be labeled `1_minimal_for_declared_atoms`; otherwise `reduced_not_proven_minimal` with the reason.
5. THE reducer SHALL stop within the approved budget and return the best confirmed candidate.

## Requirement 6: repair verification

1. A repair SHALL be a structured edit of approved fields with a precondition hash.
2. Verification SHALL run at least two fresh original trials reproducing the target failure and two fresh repaired trials where both clients pass.
3. IF any verification trial disagrees THEN the repair SHALL be `unverified`.

## Requirement 7: export

1. THE export SHALL be built from stored evidence, not generated prose.
2. THE export SHALL contain a manifest with SHA-256 of every file and the expected signature.
3. IF a known secret value or canary appears in any file THEN the export SHALL be blocked.
4. `wiretrace reproduce --manifest manifest.json --expect target-failure|repair-pass` SHALL exit 0 on match, 1 on observed mismatch, 2 on unresolved or missing prerequisites, 130 on cancel.
