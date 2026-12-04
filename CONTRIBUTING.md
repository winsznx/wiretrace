# Contributing to Wiretrace

Thanks for helping make MCP integration failures easier to reproduce.

## Set up

```bash
./scripts/bootstrap      # .env with generated secrets, dependencies, database, migrations
./scripts/dev            # API on 127.0.0.1:8000, workbench on 127.0.0.1:3000
uv run wiretrace doctor  # runner, MCP SDK and Kiro CLI versions
```

## Before you open a pull request

```bash
uv run ruff check services
uv run pytest services -q
pnpm lint && pnpm typecheck && pnpm test && pnpm build
```

The API tests create and migrate their own `<database>_test` database; they never touch your workspace.

Browser tests run against any deployment: `E2E_BASE_URL=http://127.0.0.1:3000 pnpm test:e2e`. Set `E2E_SHARED_RUN` to a published run ID to include the shared run page.

## Ground rules

- Evidence before conclusions. A result counts only when the observer or Kiro's stream-json shows it. Model text is never evidence.
- Processes start from argument lists, never through a shell.
- Redact at capture. No secret value may reach the database, logs, exports or agent prompts.
- Probes are read-only. New mutation types must keep credentials, TLS, sandboxing and approvals untouchable.
- Plain language in the UI. No em dashes in product copy.

## Commits

Imperative subject lines that say what changed (for example `Verify repairs against fresh baselines`), with a body that says why. One logical change per commit.
