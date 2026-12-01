# Security policy

## Reporting a vulnerability

Please report vulnerabilities privately through GitHub's "Report a vulnerability" button on this
repository (Security tab). Do not open a public issue for a security problem. Include steps to
reproduce, the affected version or commit, and the impact you observed.

You can expect an acknowledgement within 3 days.

## Scope

Wiretrace runs MCP servers and the Kiro CLI on the operator's machine. Issues that matter most:

- execution outside an approved scope, or a way to bypass approval binding
- secret values reaching the database, logs, exports, agent prompts or the browser
- tenant isolation between workspaces on the hosted app
- the hosted worker executing anything not derived from the curated catalog
- path traversal, symlink escape or unsafe writes in repair apply and rollback

See docs/security.md for the boundaries Wiretrace enforces and docs/limitations.md for known limits.
