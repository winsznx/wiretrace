# Compatibility

What Wiretrace runs with, where its results were recorded, and how to read them.

## Tested versions

| Component | Version |
|---|---|
| Kiro CLI | 3.8.1 |
| MCP Python SDK | 2.3.0 |
| MCP protocol | 2026-07-28 (`server/discover`) and the legacy `initialize` handshake |
| Kiro Crew | 0.14.1 |
| Platforms | macOS on Apple Silicon (local runner) and Linux x86_64 (hosted worker) |

Every trial stores the versions it ran with, so a result always says what it applies to.

## Servers and clients

- **stdio MCP servers** in any language are observed message by message, on both sides. Wire observation for Streamable HTTP servers is next on the roadmap.
- **Kiro CLI** is the Kiro client under test, run headlessly with its V3 engine. A result describes Kiro CLI on the recorded version.

## How to read a result

- **Kiro is an agent.** It can skip a tool call or change its arguments. Wiretrace reports that as unresolved (`client_not_invoked` or `probe_mismatch`) and never blames the server for it.
- **The observer relays bytes unchanged.** It adds one process between client and server, which can shift startup timing slightly. Both clients run through it, so the comparison stays fair.
- **Reduction** is minimal for the settings you declared removable, once every single removal has been tested.
- **A verified repair** was proven in repeated fresh runs under the recorded conditions.
- **Controlled scenarios** use small fixture servers with real clients to create a known condition. They are always labeled, and they show the pattern rather than the current state of a past bug.
- **Conductor sessions** start from the Crew chat. The Wiretrace app opens that chat with the investigation ready, then links the session to the run.
