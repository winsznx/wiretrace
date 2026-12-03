"""Kiro CLI trial: the installed `kiro-cli` runs the same probe through the approved server.

Isolation: each trial gets a fresh workspace with a dedicated agent file
(`.kiro/agents/wiretrace-probe.json`) that defines exactly one MCP server inline, sets
`includeMcpJson: false` so ambient global or workspace MCP servers are not started, and limits
`tools` to the approved `@server/tool`. Kiro is invoked with `--v3 --no-interactive
--output-format stream-json --require-mcp-startup --trust-tools=@server/tool`.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import anyio

from .canonical import canonical_json
from .classify import SideFacts
from .contracts import ProbeSpec, ServerConfig
from .workspace import TrialWorkspace

AGENT_NAME = "wiretrace-probe"
TOOL_ID_SAFE = re.compile(r"^[A-Za-z0-9_.-]+$")
MAX_STREAM_LINES = 5000


class KiroUnavailable(Exception):
    """Kiro CLI is missing or not signed in. The trial is blocked, never faked."""


@dataclass
class KiroStatus:
    binary: str | None
    version: str | None
    authenticated: bool | None
    detail: str
    raw: dict[str, Any] = field(default_factory=dict)


def find_kiro_binary() -> str | None:
    explicit = os.environ.get("KIRO_BIN")
    if explicit:
        return explicit if Path(explicit).is_file() and os.access(explicit, os.X_OK) else None
    return shutil.which("kiro-cli")


def _run(argv: list[str], timeout: float = 20) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)  # noqa: S603


def kiro_status() -> KiroStatus:
    binary = find_kiro_binary()
    if not binary:
        return KiroStatus(None, None, None, "Kiro CLI not found. Install it from https://kiro.dev/docs/cli/ "
                          "and set KIRO_BIN if it is not on PATH.")
    try:
        ver = _run([binary, "--version"])
    except (OSError, subprocess.TimeoutExpired) as exc:
        return KiroStatus(binary, None, None, f"could not run kiro-cli --version: {exc}")
    version = (ver.stdout or ver.stderr).strip().splitlines()[0] if (ver.stdout or ver.stderr).strip() else None
    try:
        who = _run([binary, "whoami", "--format", "json"])
    except (OSError, subprocess.TimeoutExpired) as exc:
        return KiroStatus(binary, version, None, f"could not check sign-in: {exc}")
    # `whoami` exits 0 even when signed out. Signed out prints {"account":null}; signed in prints the
    # account type (verified with kiro-cli 3.8.1: {"accountType":"BuilderId",...}).
    try:
        info = json.loads(who.stdout or "{}")
    except json.JSONDecodeError:
        info = {}
    authed = who.returncode == 0 and isinstance(info, dict) and bool(info.get("accountType"))
    detail = "Kiro CLI is signed in." if authed else "Kiro is not authenticated. Sign in using Kiro, then retry."
    if not authed and os.environ.get("KIRO_API_KEY"):
        authed = True
        detail = "Kiro CLI will use KIRO_API_KEY for headless authentication."
    return KiroStatus(binary, version, authed, detail, {"whoami_exit": who.returncode})


def agent_config(server: ServerConfig, wrapped_command: list[str], resolved_env: dict[str, str],
                 allow_skills: list[str] | None = None) -> dict[str, Any]:
    entry = server.to_kiro_entry()
    entry["command"] = wrapped_command[0]
    entry["args"] = wrapped_command[1:]
    if resolved_env:
        entry["env"] = resolved_env
    else:
        entry.pop("env", None)
    config: dict[str, Any] = {
        "name": AGENT_NAME,
        "description": "Wiretrace probe agent. Calls one approved read-only MCP tool.",
        "prompt": (
            "You are a test harness. Call exactly one MCP tool with exactly the JSON arguments you are given. "
            "Do not call any other tool. Do not retry. After the tool returns, reply with its output verbatim."
        ),
        "includeMcpJson": False,
        "mcpServers": {server.name: entry},
        "tools": [f"@{server.name}"],
    }
    skills = [h for h in (allow_skills or []) if h.startswith(f"mcp/{server.name}::")]
    if skills:
        # Kiro asks before loading an MCP-served skill; headless runs deny the load unless a skill rule
        # allows it. Only handles on this probe's own server, approved with the probe, are allowed.
        config["permissions"] = {"rules": [{"capability": "skill", "match": skills, "effect": "allow"}]}
    return config


def build_argv(binary: str, server: ServerConfig, probe: ProbeSpec, model: str | None) -> list[str]:
    for part in (server.name, probe.tool):
        if not TOOL_ID_SAFE.match(part):
            raise ValueError(f"unsafe identifier for --trust-tools: {part!r}")
    instruction = (
        f"Call the MCP tool `{probe.tool}` on server `{server.name}` exactly once with these JSON arguments: "
        f"{canonical_json(probe.arguments)}. Then reply with the tool output verbatim."
    )
    argv = [
        binary,
        "chat",
        "--v3",
        "--no-interactive",
        "--output-format",
        "stream-json",
        "--require-mcp-startup",
        "--agent",
        AGENT_NAME,
        f"--trust-tools=@{server.name}/{probe.tool}",
    ]
    if model:
        argv += ["--model", model]
    argv.append(instruction)
    return argv


def _parse_stream(lines: list[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any] | None]:
    """Parse V3 `--output-format stream-json` (ACP payload schema). Tool calls arrive as
    `sessionUpdate` records whose `update.sessionUpdate` is `tool_call` or `tool_call_update`."""
    records: list[dict[str, Any]] = []
    tool_uses: list[dict[str, Any]] = []
    run_error: dict[str, Any] | None = None
    for line in lines[:MAX_STREAM_LINES]:
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            records.append({"type": "_unparsed", "text": line[:500]})
            continue
        if not isinstance(rec, dict):
            continue
        rtype = str(rec.get("type", ""))
        data = rec.get("data") if isinstance(rec.get("data"), dict) else {}
        if rtype == "runError":
            run_error = data or {"message": str(rec.get("data"))}
        update = data.get("update") if isinstance(data.get("update"), dict) else {}
        kind = str(update.get("sessionUpdate", ""))
        if rtype == "sessionUpdate" and kind in ("agent_message_chunk", "agent_thought_chunk", "usage_update"):
            continue  # streamed text and usage chunks are summarized by runFinished and metadata
        records.append(rec)
        if rtype == "sessionUpdate" and kind in ("tool_call", "tool_call_update"):
            tool_uses.append({"type": kind, "name": update.get("title"), "kind": update.get("kind"),
                              "status": update.get("status"), "tool_call_id": update.get("toolCallId"),
                              "raw_input": update.get("rawInput")})
    return records, tool_uses, run_error


def metering(records: list[dict[str, Any]]) -> float | None:
    """Credits Kiro reported for the run (`metadata.meteringUsage`). None when not reported."""
    total = 0.0
    seen = False
    for rec in records:
        if rec.get("type") != "metadata":
            continue
        for item in (rec.get("data") or {}).get("meteringUsage") or []:
            if isinstance(item, dict) and item.get("unit") == "credit":
                total += float(item.get("value") or 0)
                seen = True
    return round(total, 6) if seen else None


async def run_kiro(
    ws: TrialWorkspace,
    server: ServerConfig,
    probe: ProbeSpec,
    env: dict[str, str],
    binary: str,
    model: str | None = None,
) -> tuple[SideFacts, dict[str, Any]]:
    facts = SideFacts()
    details: dict[str, Any] = {}
    if server.transport != "stdio":
        facts.client_error = "the Kiro runner currently observes stdio servers only"
        facts.client_error_type = "unsupported_transport"
        return facts, details

    agents_dir = ws.root / ".kiro" / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    wrapped = ws.observer_argv(server, cwd=None)
    config = agent_config(server, wrapped, env, probe.allow_skills)
    agent_path = agents_dir / f"{AGENT_NAME}.json"
    agent_path.write_text(json.dumps(config, indent=2), encoding="utf-8")
    os.chmod(agent_path, 0o600)
    if server.cwd:
        facts.notes.append("Kiro mcp.json has no documented cwd field; the server starts where Kiro launches it")

    argv = build_argv(binary, server, probe, model)
    details["argv_redacted"] = [a if not a.startswith("Call the MCP tool") else "<instruction>" for a in argv]
    details["agent_config_path"] = ".kiro/agents/wiretrace-probe.json"

    child_env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "USER", "LANG", "LC_ALL", "TMPDIR",
                                                             "SHELL", "TERM", "XDG_CONFIG_HOME", "XDG_DATA_HOME",
                                                             "KIRO_API_KEY")}
    child_env["NO_COLOR"] = "1"

    stdout_path = ws.root / "kiro-stdout.jsonl"
    stderr_path = ws.root / "kiro-stderr.log"
    deadline = probe.timeout_ms / 1000
    started = time.monotonic()
    with stdout_path.open("w", encoding="utf-8") as out, stderr_path.open("w", encoding="utf-8") as err:
        # Popen returns immediately; the loop below polls without blocking the event loop.
        proc = subprocess.Popen(  # noqa: S603, ASYNC220 - argv list, no shell
            argv, cwd=ws.root, env=child_env, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
            start_new_session=True,
        )
        try:
            while proc.poll() is None:
                if time.monotonic() - started > deadline:
                    facts.timed_out = True
                    _kill_group(proc)
                    break
                await anyio.sleep(0.1)
        except anyio.get_cancelled_exc_class():
            _kill_group(proc)
            raise
        code = proc.wait(timeout=10)
    facts.exit_code = code
    lines = stdout_path.read_text(encoding="utf-8", errors="replace").splitlines()
    records, tool_uses, run_error = _parse_stream(lines)
    facts.kiro_tool_uses = tool_uses
    facts.kiro_run_error = run_error
    if code == 3:
        facts.kiro_startup_failed = True
    elif code == 4:
        facts.notes.append("Kiro CLI exit 4: requested agent or mode unavailable")
        facts.kiro_run_error = facts.kiro_run_error or {"message": "agent unavailable (exit 4)"}
    stderr_text = stderr_path.read_text(encoding="utf-8", errors="replace")
    details["stream_record_types"] = sorted({str(r.get("type")) for r in records})
    details["credits"] = metering(records)
    details["tool_uses"] = tool_uses
    finished = next((r for r in records if r.get("type") == "runFinished"), None)
    details["run_finished"] = (finished or {}).get("data")
    details["stream_records"] = records[:400]
    details["stderr_tail"] = stderr_text[-4000:]
    return facts, details


def _kill_group(proc: subprocess.Popen[Any]) -> None:
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
