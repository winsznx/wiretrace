# Security

Wiretrace executes MCP servers and a coding agent on your behalf, so its boundaries are explicit.

## What runs, and when

- Importing a configuration never runs it. Each run needs an approval bound to the exact scope hash of the plan you reviewed: command, arguments, environment keys, tool, arguments, budget and Kiro flags.
- Probes are read-only. Tool annotations are hints, so you confirm read-only behavior yourself.
- Each trial runs in a new temporary workspace with a dedicated Kiro agent file. `includeMcpJson` is false, so your global and workspace MCP servers are not started.
- Kiro CLI runs with `--v3 --no-interactive --require-mcp-startup --trust-tools=@server/tool`. Wiretrace never passes `--trust-all-tools`.
- Processes are started from argument lists, never through a shell. Cancellation stops the whole process group.

## Data

- Redaction happens at capture, before anything is stored: sensitive keys, known secret values and their encodings, URL credentials and common token formats. Exports are scanned again, and any hit blocks the export.
- Secret values stay in the local store on the runner host. The database stores references only.
- Guest workspaces on the hosted app are isolated and expire after 24 hours. A run you choose to share stays at its public link.

## Agents

The Kiro Crew app and its workers can read redacted evidence and propose experiments or repairs. They cannot approve, apply or execute anything. Every proposal is validated against the allowlist of removable or adjustable configuration elements. Server output is treated as untrusted data.

## Repairs

A repair is a structured edit of approved fields. It cannot change the command, transport, URL or credentials. Applying to a file is a separate approval bound to the file path and its SHA-256. The runner refuses symlinks, writes a backup, replaces the file atomically and rolls back only if the file still holds what Wiretrace wrote.

## Hosted mode

The hosted app accepts curated scenario IDs only. The hosted worker re-checks every job against its own copy of the catalog and refuses anything else. There are no uploaded executables, arbitrary URLs or arbitrary commands.

## Reporting a vulnerability

See [SECURITY.md](https://github.com/winsznx/wiretrace/blob/main/SECURITY.md).
