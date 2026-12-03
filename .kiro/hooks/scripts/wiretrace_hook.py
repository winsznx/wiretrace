#!/usr/bin/env python3
"""Project hook for Kiro CLI V3. Reads the hook event JSON on stdin.

    wiretrace_hook.py guard-write   PreToolUse on write tools: block private paths (exit 2)
    wiretrace_hook.py guard-shell   PreToolUse on shell tools: block pushes and secret reads (exit 2)
    wiretrace_hook.py lint          PostToolUse on write tools: ruff on edited Python files
    wiretrace_hook.py tests         Stop: run the runner unit and property tests

Every invocation is appended to ~/.wiretrace/kiro-hooks.jsonl (outside the repo) so hook runs
can be audited for the Kiro usage write-up.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
PRIVATE = re.compile(r"(^|/)(internal/|\.env($|\.(?!example))|[^/]*\.pem$|[^/]*\.key$|runner\.json$|secrets\.json$)")
SHELL_BLOCK = re.compile(
    r"(\bgit\s+push\b|\bgh\s+(repo|release)\b|\brm\s+-rf\s+/|cat\s+[^|;]*\.env\b|\binternal/|secrets\.json|"
    r"--trust-all-tools)"
)


def log(kind: str, event: dict[str, Any], decision: str, detail: str = "") -> None:
    path = Path(os.environ.get("WIRETRACE_HOME", Path.home() / ".wiretrace")) / "kiro-hooks.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": time.time(), "hook": kind, "event": event.get("hook_event_name"),
                             "tool": event.get("tool_name"), "decision": decision, "detail": detail[:300]}) + "\n")


def strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in strings(v)]
    return []


def relative(p: str) -> str:
    try:
        return str(Path(p).resolve().relative_to(ROOT))
    except (ValueError, OSError):
        return p


def main() -> int:
    kind = sys.argv[1] if len(sys.argv) > 1 else ""
    raw = sys.stdin.read()
    try:
        event = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        event = {}
    tool_input = event.get("tool_input") or {}

    if kind == "guard-write":
        for value in strings(tool_input):
            if "/" in value or value.startswith("."):
                rel = relative(value)
                if PRIVATE.search(rel):
                    log(kind, event, "deny", rel)
                    print(f"Blocked by .kiro/hooks: {rel} is private (internal notes, secrets or keys) and must "
                          "never be written by an agent.", file=sys.stderr)
                    return 2
        log(kind, event, "allow")
        return 0

    if kind == "guard-shell":
        command = " ".join(strings(tool_input))
        match = SHELL_BLOCK.search(command)
        if match:
            log(kind, event, "deny", match.group(0))
            print(f"Blocked by .kiro/hooks: `{match.group(0)}` is not allowed for agents in this repository. "
                  "Publishing, deleting outside the workspace and reading secrets need a human.", file=sys.stderr)
            return 2
        log(kind, event, "allow")
        return 0

    if kind == "lint":
        files = [relative(v) for v in strings(tool_input) if v.endswith(".py")]
        files = [f for f in files if (ROOT / f).is_file()]
        if not files:
            return 0
        proc = subprocess.run(["uv", "run", "ruff", "check", "--quiet", *files], cwd=ROOT, capture_output=True,
                              text=True, check=False)
        log(kind, event, "clean" if proc.returncode == 0 else "findings", " ".join(files))
        if proc.returncode != 0:
            print(f"ruff findings in {', '.join(files)}. Fix them before finishing:\n{proc.stdout[-2500:]}")
        return 0

    if kind == "tests":
        proc = subprocess.run(["uv", "run", "pytest", "services/runner/tests", "-q", "-x", "-p", "no:cacheprovider"],
                              cwd=ROOT, capture_output=True, text=True, check=False)
        tail = (proc.stdout + proc.stderr)[-2000:]
        log(kind, event, "pass" if proc.returncode == 0 else "fail", tail.splitlines()[-1] if tail else "")
        if proc.returncode != 0:
            print(json.dumps({"decision": "block",
                              "reason": f"Runner tests fail. Fix them before finishing:\n{tail}"}))
        return 0

    print(f"unknown hook kind {kind!r}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
