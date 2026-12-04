# Kiro Crew app

The Wiretrace Crew app lives in its own repository: [winsznx/wiretrace-crew](https://github.com/winsznx/wiretrace-crew). It was verified with Kiro Crew 0.14.1.

## What it adds to Crew

- **A Wiretrace page** in the sidebar. You pair it with a Wiretrace workspace, pick an investigation and start a Conductor chat about it.
- **The `wiretrace` MCP server**, with tools that read redacted evidence and propose experiments and repairs: `get_investigation`, `get_evidence`, `list_allowed_mutations`, `propose_experiment`, `get_experiment_result`, `propose_repair`, `link_crew_session`, `list_monitors` and `run_saved_probe`.
- **Four workers**, each limited to this app's tools (`@wiretrace:wiretrace`): protocol investigator, environment investigator, reduction investigator and verification reviewer. A monitor agent runs scheduled checks.
- **The `wiretrace-investigation` skill**, which tells the conductor how to split the work, poll results, replan once and report.
- **A Command Bar entry**, "Investigate with Wiretrace".
- **A paused hourly cron** for regression monitors. You can also ask a Bot to create its own schedule from the monitors section.

## Install

```bash
kirocrew app install https://github.com/winsznx/wiretrace-crew.git --ref main
```

Then open the Crew dashboard, go to **App Store → Installed → Wiretrace** and enable it. Crew asks you to trust a third-party app before it runs the app's backend and MCP server.

## Pair

1. In Wiretrace, open **Setup** and select **Create Crew pairing token**.
2. In Crew, open **Wiretrace**, paste the token and select **Pair**.

The app stores its credential in its own data folder, `~/.kiro/crew/apps/wiretrace/data/link/link.json` (mode 600). That folder is listed in `agentReadOnlyDirs`, so agent file tools cannot rewrite it.

## What agents can and cannot do

Agents can read evidence and propose. Wiretrace validates every proposal against the allowlist and the budget you approved, then runs it as fresh paired trials. Agents cannot approve experiments, approve or apply repairs, run shell commands through these tools, or reach another workspace. Evidence text comes from the server under test, and the tools label it as untrusted data.

## Conductor sessions

Crew starts Conductor work from a chat. The app opens that chat with `useChatLauncher().openChat`, seeded with the investigation ID. The conductor calls `link_crew_session`, and the Wiretrace run page then shows the Crew session ID. Each experiment a worker proposes records the worker role and task ID.

## Scheduled checks

A Bot or the app's cron calls `run_saved_probe` with a monitor ID, the monitor's scope hash and a schedule instance. Wiretrace drops a repeated schedule instance and refuses a scope hash that no longer matches. Checks run only while the Crew gateway runs, and a missed schedule shows as not run, never as a pass.

Crew asks for approval before an agent uses a tool, and a scheduled job has nobody there to answer. To let checks run unattended, set the job to approve its tools: `kirocrew cron update <job id> --approval-mode auto`. The monitor agent can only use this app's tools, and Wiretrace still runs only the probe you approved. You can also repeat any saved check yourself from **Monitors**.

## The backend

The app backend is a standard-library HTTP server bound to loopback. Every request except `/health` must carry the gateway's `X-KiroCrew-Proxy-V2` signature with a single-use nonce, so other local processes cannot call it directly.
