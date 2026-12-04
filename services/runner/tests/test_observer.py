"""The observer sits between a client and its server, so it must not change a single byte."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ECHO = "import shutil, sys; shutil.copyfileobj(sys.stdin.buffer, sys.stdout.buffer)"


def observe(log: Path, command: list[str], stdin: bytes = b"") -> subprocess.CompletedProcess[bytes]:
    argv = [sys.executable, "-m", "wiretrace_runner.observer", "--log", str(log), "--side", "reference",
            "--trial", "t1", "--", *command]
    return subprocess.run(argv, input=stdin, capture_output=True, timeout=30, check=False)


def records(log: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


def test_relays_bytes_unchanged_and_logs_both_directions(tmp_path: Path) -> None:
    request = b'{"jsonrpc":"2.0","id":1,"method":"tools/list"}\n'
    payload = request + b'  {"spaced" :  "\xc3\xa9"}\r\n' + b"\xff\xfe not json\n" + b"no trailing newline"
    log = tmp_path / "observer.jsonl"

    done = observe(log, [sys.executable, "-c", ECHO], payload)

    assert done.returncode == 0
    assert done.stdout == payload
    frames = [r for r in records(log) if r["kind"] == "frame"]
    for direction in ("c2s", "s2c"):
        seen = [f for f in frames if f["dir"] == direction]
        assert seen[0]["msg"]["method"] == "tools/list"
        assert len(seen) == 4


def test_large_frames_are_relayed_whole_and_logged_truncated(tmp_path: Path) -> None:
    payload = b"x" * (3 * 1024 * 1024) + b"\n"
    log = tmp_path / "observer.jsonl"

    assert observe(log, [sys.executable, "-c", ECHO], payload).stdout == payload
    assert all(r["truncated"] for r in records(log) if r["kind"] == "frame")


def test_records_exit_code_and_stderr(tmp_path: Path) -> None:
    log = tmp_path / "observer.jsonl"
    done = observe(log, [sys.executable, "-c", "import sys; sys.stderr.write('boom'); sys.exit(7)"])

    assert done.returncode == 7
    assert done.stderr == b"boom"
    logged = records(log)
    assert next(r for r in logged if r["kind"] == "process_exit")["exit_code"] == 7
    assert next(r for r in logged if r["kind"] == "stderr")["text"] == "boom"


def test_missing_executable_is_recorded(tmp_path: Path) -> None:
    log = tmp_path / "observer.jsonl"
    assert observe(log, ["wiretrace-no-such-binary"]).returncode == 127
    assert records(log)[0]["ok"] is False
