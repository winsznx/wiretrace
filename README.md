# Wiretrace

Turn broken MCP integrations into reproducible bug reports and verified fixes.

Wiretrace compares the same MCP server through a reference client (the official MCP Python SDK) and the actual Kiro CLI, isolates a reproducible failure with controlled experiments, and generates an executable reproduction another developer can run.

Built for developers integrating MCP servers, maintainers receiving bug reports, and platform engineers checking compatibility after upgrades.

> Status: under active development for Kiroween 2026. This README is updated as each part is verified against real runs. Claims below describe what is implemented, not measured results.

## How it works

1. **Compare.** Both clients call the same approved, read-only tool. A byte-transparent stdio observer records every JSON-RPC frame on each side. Wiretrace aligns the traces by protocol stage (process, transport, handshake, list, call, response) and reports the first stage where they differ.
2. **Isolate.** With your approval, Wiretrace removes optional configuration elements on disposable copies and keeps only removals that still reproduce the exact failure signature in repeated fresh trials.
3. **Verify.** A proposed repair counts only after the original failure reproduces and both clients pass the repaired probe in repeated checks.
4. **Export.** A ZIP with REPORT.md, redacted traces, a manifest with SHA-256 digests, `reproduce.sh` and a regression test.

## Repository layout

```
services/runner   wiretrace_runner: observer, reference client, Kiro CLI adapter, comparator, reducer, repair, export, CLI
services/api      wiretrace_api: FastAPI control plane, Postgres state machine, approvals, job leases, SSE
apps/web          Next.js workbench and landing page
examples/catalog  curated, labeled scenarios
docs/             setup, security, limitations
.kiro/            specs and steering used to build Wiretrace with Kiro
```

## Setup

See [docs/setup.md](docs/setup.md).

## License

MIT. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
