---
inclusion: always
---

# Wiretrace product rules

Wiretrace is an MCP integration debugger. It runs the same authorized, read-only probe through a reference MCP client (the official Python SDK) and through the real Kiro CLI, compares what was actually observed, isolates the failing configuration with controlled experiments, verifies repairs by repeating the probe, and exports a reproduction another developer can run.

## Evidence before conclusions

- A conclusion must point at observed evidence: a trace event, a process exit, a stream-json record from Kiro CLI, or an oracle verdict computed from those.
- Model text is never evidence of a tool call. Kiro "said it called the tool" does not count. The stdio observer or a Kiro `toolUse`/`toolResult` record has to show it.
- When something was not observed, say `not_observed` and explain why. Never fill a gap with a guess.
- `first_divergence` means the earliest comparable stage where the two clients positively differ. It is not a root cause.
- Outcomes are one of: Failure reproduced, Both clients passed, Both clients failed, Client divergence, Inconclusive, Repair verified, Repair rejected, Cancelled, Partial evidence.
- A repair is verified only after repeated fresh trials where both clients meet the probe semantics. One mismatch means unverified.

## Scenario labels

- `controlled`: an authored fixture or configuration condition. Always labeled. It is not evidence that a historical defect still exists.
- `historical`: a public issue report used as inspiration. Never claimed as a current bug.
- `observed`: a result from a real run on a user's own target.

## Copy rules

- No em dashes in UI or docs copy. Use commas, periods or colons.
- Use the concrete vocabulary: server, client, MCP configuration, tool call, transport, failure, trace, experiment, reproduction, regression.
- No invented numbers, testimonials, logos or benchmark claims. Every metric comes from the database.
- Runtime strings with `{placeholders}` are always interpolated from real values.
