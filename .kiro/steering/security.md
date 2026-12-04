---
inclusion: always
---

# Security boundaries

- Importing a configuration never executes it. Execution requires an approval bound to the exact scope hash (config hash, probe hash, executable, allowed mutations, budget, expiry).
- Probes are read-only. Tool annotations are hints, not proof. The operator confirms read-only behavior.
- Kiro CLI runs with `--v3 --no-interactive --require-mcp-startup` and `--trust-tools` scoped to the single approved tool, `@server/tool`. Never `--trust-all-tools`.
- Each trial runs in a fresh temporary workspace with its own `.kiro/settings/mcp.json`. Never edit the user's global `~/.kiro` configuration.
- Hosted mode accepts only curated scenario IDs, and the worker checks every job against its own copy of the catalog. No uploaded executables, arbitrary URLs or arbitrary commands reach the worker.
- Agents (Crew workers) can propose experiments and repairs. They cannot approve, apply or execute. The engine validates every proposal against the allowlist.
- Repairs never remove credentials, TLS validation, sandboxing, approvals or network restrictions.
- Exports are scanned for secret canaries and known secret values before they are written. A hit blocks the export.
- No secrets in `.kiro/`, in commits, in logs or in error messages.
