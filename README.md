# Wiretrace

**Wiretrace is an MCP integration debugger for Kiro: it runs the same MCP tool call through the official MCP SDK and the real Kiro CLI, finds where they differ, isolates the failing configuration, verifies a fix, and exports a reproduction another developer can run.**

[![ci](https://github.com/winsznx/wiretrace/actions/workflows/ci.yml/badge.svg)](https://github.com/winsznx/wiretrace/actions/workflows/ci.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-black.svg)](LICENSE)
![Python 3.13](https://img.shields.io/badge/python-3.13-3776AB.svg)
![Next.js 16](https://img.shields.io/badge/next.js-16-black.svg)
![Kiro CLI 3.8](https://img.shields.io/badge/Kiro%20CLI-3.8.1-6a4fe0.svg)

When an MCP server works in one client and fails in Kiro, both observations are true and neither tells you why. Wiretrace records every JSON-RPC message from both clients against fresh copies of the server, lines the two recordings up step by step, and reports the first step where they disagree. With your approval it then removes optional settings until only the ones that cause the failure remain, tests a proposed fix in repeated fresh runs, and packages the evidence as a bug report with a script and a regression test.

**Demo video:** https://youtu.be/z1TsiBk6GZw · **Live app:** https://wiretrace-gray.vercel.app · **Shared run:** https://wiretrace-gray.vercel.app/runs/6aee11b1-10e6-45f2-a821-8de85d2b878a · **Kiro Crew app:** https://github.com/winsznx/wiretrace-crew

## What it is

- **Workbench** (`apps/web`): a Next.js app with live examples, the run view, traces, experiments, repair review, reports, monitors and shareable read-only runs.
- **Engine and CLI** (`services/runner`): the stdio observer, the reference client on the official MCP Python SDK, the Kiro CLI adapter, comparison, reduction, repair verification, exports and `wiretrace reproduce`.
- **Control plane** (`services/api`): FastAPI and PostgreSQL with scope-bound approvals, leased jobs claimed by the runner, live updates and tenant isolation.
- **Kiro Crew app** ([wiretrace-crew](https://github.com/winsznx/wiretrace-crew)): Conductor workers read redacted evidence and propose experiments through scoped MCP tools.

## The problem it solves

1. A server that passes a direct test can still fail when Kiro launches it, and the two results disagree without saying where.
2. Client logs and model output do not show what was actually sent over the wire.
3. Real MCP configurations carry many settings, and it is unclear which one matters.
4. A fix that works on one machine is not proof, and a vague bug report is hard for a maintainer to act on.

Wiretrace answers each with observed evidence: both clients' wire traffic, a stage-by-stage comparison, a reduced configuration that still fails, a fix verified in fresh repeated runs, and a package the maintainer can rerun.

The pattern comes from a real report, [Kiro issue #8031](https://github.com/kirodotdev/Kiro/issues/8031), where a Python stdio server worked when tested directly but timed out when Kiro launched it. The bundled scenarios recreate that condition with real clients and small, labeled fixture servers, so you can watch it happen and fix it.

## How it works

```mermaid
flowchart LR
  P[Approved read-only probe] --> R[Official MCP SDK client]
  P --> K[kiro-cli chat --v3 --no-interactive]
  R --> O1[stdio observer] --> S1[server copy A]
  K --> O2[stdio observer] --> S2[server copy B]
  O1 --> C[Stage-aligned comparison]
  O2 --> C
  K -- stream-json --> C
  C --> V{Stable target failure?}
  V -- yes --> X[Reduce settings on disposable copies]
  X --> F[Verify proposed fix in fresh runs]
  F --> E[Export reproduction ZIP]
  V -- no --> E
```

1. **Run both clients.** Each trial gets a fresh temporary workspace. The reference side uses the SDK `Client`; the Kiro side runs `kiro-cli chat --v3 --no-interactive --output-format stream-json --require-mcp-startup --trust-tools=@server/tool` with a dedicated agent file that loads only the approved server.
2. **Record the wire.** A byte-transparent observer sits between each client and its server copy and logs every JSON-RPC frame in both directions. Kiro's own stream-json records add its tool calls and metered credits.
3. **Compare.** Both recordings are aligned by stage: start, connect, handshake, list tools, tool call, response. The first stage where both were observed and differ is reported. A trial passes only when the tool call and a matching response were observed.
4. **Reduce.** With an experiments approval, optional settings are removed in groups (ddmin) and a removal is kept only when repeated runs reproduce the exact failure signature with a passing reference client. Every remaining single removal is then tested, and the result is rerun fresh.
5. **Verify.** A repair is a structured edit bound to the configuration it was proposed for. It counts as verified only when the original failure reproduces and both clients pass the repaired configuration in fresh repeated runs.
6. **Export.** `REPORT.md`, both traces, the manifest with SHA-256 of every file, `reproduce.sh` and `tests/regression.test.ts`.

## Key features

| Area | Capability |
|---|---|
| Real clients | Official MCP Python SDK 2.3 (modern 2026-07-28 and legacy handshake) and the installed Kiro CLI, never a simulation |
| Evidence | Every JSON-RPC frame from both clients, redacted at capture; unobserved stages are reported as not observed |
| Comparison | Stage alignment with protocol-era differences reported separately from failures |
| Reduction | Target-preserving ddmin over an allowlist of removable settings, with a minimality label |
| Repair | Structured edits, separate approvals to test and to apply, atomic local apply with backup and conditional rollback |
| Skills | Observes the MCP skills extension (`io.modelcontextprotocol/skills`): discovery, denied loading and approved loading |
| Kiro Crew | Conductor workers propose experiments and repairs through scoped tools; only the operator approves |
| Monitors | Saved probes repeated from Wiretrace or on a Kiro Crew schedule, and compared with their baseline; a changed setup blocks the monitor instead of re-approving it |
| Sharing | Read-only public pages for finished runs, opt in per run |
| Safety | Scope-hash approvals, CSRF and origin checks, workspace isolation, hosted mode runs curated scenarios that the worker checks against its own copy of the catalog |

## Verified results

Measured from Dec 2 to 4, 2026 with Kiro CLI 3.8.1 and MCP Python SDK 2.3.0, on macOS arm64 (local runner) and Linux x86_64 (hosted worker). Hosted rows link to the public run with both clients' recorded messages. Local rows name the run and how it was produced.

| Scenario | Result | Evidence |
|---|---|---|
| Healthy server | Both clients called the tool and got the expected response, 2 of 2 paired runs | [shared run c00e15d9](https://wiretrace-gray.vercel.app/runs/c00e15d9-d627-4b4f-a38b-407e771b6b27) (hosted, Linux) |
| Slow startup (8 s) with `timeout: 3000` | Kiro exited with code 3 at connect while the reference client passed, 2 of 2 paired runs | [shared run 6aee11b1](https://wiretrace-gray.vercel.app/runs/6aee11b1-10e6-45f2-a821-8de85d2b878a) (hosted, Linux) |
| Same, reduced | 4 of 5 optional settings removed; only `timeout` was needed. Status `1_minimal_for_declared_atoms`, 4 oracle tests, confirmed fresh | run 22a5a973 (local, macOS); repeat with `uv run python scripts/smoke.py --spawn-runner --scenario startup-timeout --full` |
| Same, repaired | `timeout 3000 → 60000` verified: original failure reproduced 2/2, both clients passed 2/2 | [shared run 7ddfc2b0](https://wiretrace-gray.vercel.app/runs/7ddfc2b0-65b7-47f1-996f-f4e8ff0322d2) (hosted, Linux) |
| Crew worker hypotheses `timeout = 15000` and `timeout = 10000` | Wiretrace ran both and contradicted both: the failure reproduced 2/2 each. At 15000, Kiro waited about 7.5 s on `server/discover`, restarted the server, waited about 7.5 s on `initialize`, and gave up | run eb1f05af (local, macOS), proposed by `environment_investigator` and `reduction_investigator` in a Conductor session |
| Full loop in one public run | Failure reproduced 2/2, fix approved and verified 2/2, reproduction package exported. This is the run in the demo video | [shared run b5980629](https://wiretrace-gray.vercel.app/runs/b5980629-3822-4599-9fee-60804fc06c7e) (hosted, Linux) |
| Saved check repeated | Both clients ran again and the result matched the baseline: `unchanged`. A check whose approved setup had changed refused to run | run f7472e10 (local, macOS), started from **Monitors** |
| Tool error on both sides | Both clients called the tool and both saw the same error result, so Wiretrace reports a shared server failure, 2 of 2 | [shared run c77baaa1](https://wiretrace-gray.vercel.app/runs/c77baaa1-1b3d-47a1-9cca-8c15155c6f94) (hosted, Linux) |
| Server-supplied skill, not approved | Kiro sent `skills/list`; its load attempt was not permitted and it never read `SKILL.md`; the probe passed 2/2 | [shared run e6bc6994](https://wiretrace-gray.vercel.app/runs/e6bc6994-03b3-4b32-8c75-aff4bafb8431) (hosted, Linux) |
| Server-supplied skill, approved for `mcp/skills::*` | Kiro sent `skills/list`, read `SKILL.md` with `resources/read`, loaded `mcp/skills::wiretrace-probe-check`, then called the tool, 2/2 | [shared run fc4da425](https://wiretrace-gray.vercel.app/runs/fc4da425-e630-48b8-85f1-125d5f135d38) (hosted, Linux) |
| Kiro trial cost | 0.04 to 0.12 credits when Kiro reaches the model, 0 when it fails at MCP startup (from `metadata.meteringUsage`). The Conductor session behind the two worker experiments used 17.2 credits and stopped at its budget | stream-json records on every Kiro trial, shown as trial notes |

Repeat any scenario with the [Quick start](#quick-start) below, or open **Examples** in the live app.

## How it is built

- **Evidence before conclusions.** A verdict needs observed traffic; model text never counts as a tool call.
- **Read-only probes and explicit approvals.** Importing never runs anything; every run, experiment budget, repair test and local apply has its own approval bound to an exact hash.
- **Argument lists, never shells.** Processes are spawned from argv and stopped as a process group.
- **Redact at capture.** Secret values stay in a local store and never reach the database, logs, exports or agent prompts.
- **Built with Kiro.** Specs in [`.kiro/specs`](.kiro/specs), steering in [`.kiro/steering`](.kiro/steering), and hooks in [`.kiro/hooks`](.kiro/hooks). Kiro CLI implemented the skills fixture headlessly from its spec; on that run the shell guard checked 40 commands, the write guard about 10 file writes, and the ruff hook returned findings 7 times before the Stop hook's test run passed.

| Milestone | State |
|---|---|
| Observed dual-client baseline, comparison, classification | Built |
| Reduction, repair verification, local apply and rollback | Built |
| Reproduction export and `wiretrace reproduce` | Built |
| Workbench, landing page, shareable runs | Built |
| Hosted curated examples with a dedicated worker | Built |
| Kiro Crew app with Conductor workers and monitors | Built |
| Server-supplied skills scenario | Built |
| Streamable HTTP wire observation | Next |
| Windows runner verification | Planned |

## Quick start

Prerequisites: Docker, Python 3.13 with [uv](https://docs.astral.sh/uv/), Node.js 22+ with pnpm 10, and [Kiro CLI](https://kiro.dev/docs/cli/) signed in with `kiro-cli login`.

```bash
git clone https://github.com/winsznx/wiretrace.git
cd wiretrace
./scripts/bootstrap        # .env with generated secrets, dependencies, PostgreSQL, migrations
./scripts/dev              # API on 127.0.0.1:8000, workbench on http://127.0.0.1:3000
```

Then open http://127.0.0.1:3000/app/setup, select **Create pairing token**, and run the command it shows:

```bash
uv run wiretrace runner --api http://127.0.0.1:8000 --token wtp_...
```

Open **Examples**, choose **Slow startup and a short connection timeout**, and select **Review and start**.

## Reproduce the results

1. Run the test suites (expected: all pass; the API suite builds its own `wiretrace_test` database from the migrations).
   ```bash
   uv run ruff check services && uv run pytest services -q
   pnpm lint && pnpm typecheck && pnpm test
   ```
2. Check the runner and Kiro CLI (expected: `"authenticated": true` and your Kiro version).
   ```bash
   uv run wiretrace doctor
   ```
3. Run the startup-timeout baseline, reduction, repair verification and export through the real API and runner (expected: `failure_reproduced`, a `1_minimal_for_declared_atoms` reduction keeping `timeout`, `repair: verified`, and an export digest).
   ```bash
   uv run python scripts/smoke.py --spawn-runner --scenario startup-timeout --full
   ```
4. Rerun an exported package on another machine (expected exit code 0 when the recorded failure reproduces).
   ```bash
   cd wiretrace-reproduction && ./reproduce.sh
   ```

## Run it anywhere

| Environment | How |
|---|---|
| Laptop | `./scripts/bootstrap && ./scripts/dev`, then pair the runner next to your signed-in Kiro CLI |
| Server or VPS | `docker compose -f infra/compose.hosted.yml --env-file .env.hosted up -d --build` behind your own TLS proxy; sign the worker in with `docker compose ... exec wiretrace-worker kiro-cli login --use-device-flow` |
| Vercel | Deploy `apps/web` with `API_INTERNAL_URL` set to your API's HTTPS address |
| CLI only | `uv run wiretrace run --config mcp.json --server NAME --tool TOOL` with no database |

## Command reference

| Command | What it does |
|---|---|
| `wiretrace doctor` | Prints runner, MCP SDK and Kiro CLI versions and sign-in state |
| `wiretrace run --config F --server N --tool T [--args JSON]` | Runs a baseline comparison from an `mcp.json` file |
| `wiretrace reproduce --manifest M --expect target-failure\|repair-pass` | Reruns an export; exits 0 match, 1 mismatch, 2 unresolved, 130 cancelled |
| `wiretrace runner --api URL [--token T]` | Pairs with an API and executes approved jobs |
| `wiretrace-status-fixture`, `wiretrace-skills-fixture` | Controlled fixture servers used by the examples |

The HTTP API is documented at `/api/docs` on any running instance.

## Project structure

```
.kiro/               specs, steering and hooks used to build Wiretrace with Kiro
apps/web/            Next.js workbench, landing page and shared run pages
services/runner/     wiretrace_runner: observer, clients, comparison, reduction, repair, export, CLI, fixtures
services/api/        wiretrace_api: FastAPI control plane, models, migrations, tests
examples/catalog/    curated scenarios, labeled as controlled
infra/               API, web and worker images; hosted compose stack
docs/                setup, architecture, security, Crew app, verification, compatibility
scripts/             bootstrap, dev and the end-to-end smoke test
```

## Documentation

- [Setup](docs/setup.md): install, pair the runner, local secrets, troubleshooting
- [Architecture](docs/architecture.md): components, the runner protocol, observed Kiro CLI behavior
- [Verification](docs/verification.md): what each outcome means and how results are decided
- [Security](docs/security.md): approvals, redaction, agent boundaries, hosted mode
- [Kiro Crew app](docs/crew.md): install, pairing, Conductor sessions, scheduled checks
- [Compatibility](docs/compatibility.md): tested versions, platforms and servers, and how to read a result

## Contributing and security

See [CONTRIBUTING.md](CONTRIBUTING.md), [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), [SECURITY.md](SECURITY.md) and [CHANGELOG.md](CHANGELOG.md). Results describe the tested Kiro CLI versions and platforms listed above.

## License

MIT. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
