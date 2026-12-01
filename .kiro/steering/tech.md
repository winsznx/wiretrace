---
inclusion: always
---

# Technology and conventions

## Stack

- `services/runner`: Python 3.13 package `wiretrace_runner`. Owns trial execution, the stdio observer, the reference MCP client, the Kiro CLI adapter, evidence normalization, the comparator, the oracle, the ddmin reducer, repair verification and export. Ships the `wiretrace` CLI.
- `services/api`: Python 3.13 package `wiretrace_api`. FastAPI, SQLAlchemy 2, Alembic, PostgreSQL. Owns workspaces, sessions, the investigation state machine, approvals, the job lease queue, SSE and artifacts. Imports shared models from `wiretrace_runner.contracts`.
- `apps/web`: Next.js App Router, TypeScript, Tailwind. Talks only to the API.
- Package managers: `uv` with `uv.lock` for Python, `pnpm` with `pnpm-lock.yaml` for TypeScript. Never hand-write lockfiles.

## Rules

- Spawn processes with argv lists. Never `shell=True`, never string interpolation into a shell.
- Every hash is SHA-256 over canonical JSON (`sort_keys=True`, `separators=(",", ":")`, UTF-8). Use `wiretrace_runner.canonical`.
- Wire format is snake_case JSON. API responses use `{data, meta: {request_id}}`. Errors use `application/problem+json`.
- Timestamps are UTC `timestamptz`. Durations use monotonic nanoseconds relative to the trial origin.
- Redact before persisting. Raw secret values never reach the database, logs, exports or agent prompts.
- Property-based tests use Hypothesis (Python) and fast-check (TypeScript) with pinned example counts.
- Pin versions that were actually installed. Record the Kiro CLI version, MCP SDK version and protocol revision on every trial.
