---
inclusion: always
---

# Repository structure

```
.kiro/                 specs, steering, hooks and agents used to build Wiretrace
apps/web/              Next.js workbench and landing page
services/runner/       wiretrace_runner: execution engine and `wiretrace` CLI
services/api/          wiretrace_api: FastAPI control plane
examples/fixtures/     authored MCP fixture servers used by controlled scenarios
examples/catalog/      curated scenario descriptors (pinned, signed for hosted mode)
tests/                 cross-service integration, property, security and e2e suites
docs/                  setup, architecture, security, limitations, crew, verification
scripts/               bootstrap, verify, smoke, backup, restore
infra/                 Dockerfiles and worker policy
```

- Unit tests live next to their package (`services/*/tests`). Cross-service tests live in `tests/`.
- Fixture servers are small, readable and labeled `controlled`. They never pretend to be third-party servers.
- The private `internal/` folder is ignored and never committed.
