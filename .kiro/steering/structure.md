---
inclusion: always
---

# Repository structure

```
.kiro/                 specs, steering and hooks used to build Wiretrace
apps/web/              Next.js workbench, landing page and shared run pages
services/runner/       wiretrace_runner: execution engine, `wiretrace` CLI and fixture servers
services/api/          wiretrace_api: FastAPI control plane and migrations
examples/catalog/      curated scenario descriptors
docs/                  setup, architecture, security, compatibility, crew, verification
scripts/               bootstrap, dev and the end-to-end smoke test
infra/                 API, web and worker images; hosted compose stack
```

- Tests live next to their package: `services/*/tests`, `apps/web/tests` (unit) and `apps/web/e2e` (browser).
- Fixture servers live in `services/runner/src/wiretrace_runner/fixtures`. They are small, readable and labeled `controlled`, and never pretend to be third-party servers.
- The private `internal/` folder is ignored and never committed.
