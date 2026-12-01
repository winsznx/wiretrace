"""Byte-transparent stdio observer.

Usage (spawned by a client in place of the real server):

    python -m wiretrace_runner.observer --log LOG --side SIDE --trial ID -- COMMAND [ARGS...]

The observer launches COMMAND, copies the client's stdin to the child's stdin and the
child's stdout to the client's stdout without modifying a single byte, and relays stderr.
On the side, it splits each direction into newline-delimited JSON-RPC frames and appends
one JSONL record per frame to LOG. Logging never writes to the protocol stdout.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from typing import IO, Any

MAX_FRAME_LOG_BYTES = 1024 * 1024
MAX_STDERR_LOG_BYTES = 256 * 1024
CHUNK = 65536
OBSERVER_VERSION = "1"


def _utc() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


class FrameLog:
    def __init__(self, path: str, side: str, trial: str) -> None:
        self._fh: IO[str] = open(path, "a", encoding="utf-8", buffering=1)  # noqa: SIM115
        self._lock = threading.Lock()
        self._seq = 0
        self._origin = time.monotonic_ns()
        self._side = side
        self._trial = trial
        self._stderr_bytes = 0

    def write(self, kind: str, **fields: Any) -> None:
        with self._lock:
            self._seq += 1
            record = {
                "seq": self._seq,
                "kind": kind,
                "side": self._side,
                "trial": self._trial,
                "mono_ns": time.monotonic_ns() - self._origin,
                "utc": _utc(),
                **fields,
            }
            self._fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def stderr(self, data: bytes) -> None:
        if self._stderr_bytes >= MAX_STDERR_LOG_BYTES:
            return
        room = MAX_STDERR_LOG_BYTES - self._stderr_bytes
        excerpt = data[:room]
        self._stderr_bytes += len(excerpt)
        self.write("stderr", text=excerpt.decode("utf-8", "replace"), truncated=len(excerpt) < len(data))

    def close(self) -> None:
        with self._lock:
            self._fh.close()


class FrameSplitter:
    """Accumulates bytes for one direction and logs each complete newline-delimited frame."""

    def __init__(self, log: FrameLog, direction: str) -> None:
        self._log = log
        self._dir = direction
        self._buf = bytearray()
        self._dropping = False
        self._dropped = 0

    def feed(self, data: bytes) -> None:
        start = 0
        while True:
            nl = data.find(b"\n", start)
            if nl < 0:
                self._append(data[start:])
                return
            self._append(data[start:nl])
            self._emit()
            start = nl + 1

    def _append(self, part: bytes) -> None:
        if self._dropping:
            self._dropped += len(part)
            return
        room = MAX_FRAME_LOG_BYTES - len(self._buf)
        if len(part) > room:
            self._buf.extend(part[:room])
            self._dropped += len(part) - room
            self._dropping = True
        else:
            self._buf.extend(part)

    def _emit(self) -> None:
        raw = bytes(self._buf)
        truncated = self._dropping
        size = len(raw) + self._dropped
        self._buf.clear()
        self._dropping = False
        self._dropped = 0
        stripped = raw.strip()
        if not stripped:
            return
        message: Any = None
        parse_error: str | None = None
        if not truncated:
            try:
                message = json.loads(stripped)
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                parse_error = f"{type(exc).__name__}: {exc}"
        fields: dict[str, Any] = {"dir": self._dir, "bytes": size, "truncated": truncated}
        if isinstance(message, dict):
            fields["msg"] = message
        elif message is not None:
            fields["msg"] = message
        else:
            fields["raw_excerpt"] = stripped[:2048].decode("utf-8", "replace")
            if parse_error:
                fields["parse_error"] = parse_error
        self._log.write("frame", **fields)

    def flush(self) -> None:
        if self._buf or self._dropping:
            self._emit()


def _pump(src_fd: int, dst: IO[bytes] | int, splitter: FrameSplitter | None, log: FrameLog | None = None) -> None:
    try:
        while True:
            try:
                data = os.read(src_fd, CHUNK)
            except OSError:
                break
            if not data:
                break
            try:
                if isinstance(dst, int):
                    view = memoryview(data)
                    while view:
                        written = os.write(dst, view)
                        view = view[written:]
                else:
                    dst.write(data)
                    dst.flush()
            except (BrokenPipeError, OSError):
                break
            if splitter is not None:
                splitter.feed(data)
            if log is not None:
                log.stderr(data)
    finally:
        if splitter is not None:
            splitter.flush()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wiretrace-observer")
    parser.add_argument("--log", required=True)
    parser.add_argument("--side", required=True)
    parser.add_argument("--trial", required=True)
    parser.add_argument("--cwd", default=None)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    ns = parser.parse_args(argv)
    command = ns.command[1:] if ns.command and ns.command[0] == "--" else ns.command
    if not command:
        parser.error("missing target command after --")

    log = FrameLog(ns.log, ns.side, ns.trial)
    started = time.monotonic()
    try:
        child = subprocess.Popen(  # noqa: S603 - argv list, no shell
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=ns.cwd,
            start_new_session=True,
        )
    except OSError as exc:
        log.write("process_start", ok=False, argv0=command[0], error=f"{type(exc).__name__}: {exc}",
                  observer_version=OBSERVER_VERSION, cwd=ns.cwd or os.getcwd())
        log.close()
        sys.stderr.write(f"wiretrace observer: could not start target: {exc}\n")
        return 127

    log.write("process_start", ok=True, pid=child.pid, argv0=command[0], argc=len(command),
              observer_version=OBSERVER_VERSION, cwd=ns.cwd or os.getcwd())

    def _terminate(signum: int, _frame: Any) -> None:
        log.write("signal", signal=signal.Signals(signum).name)
        try:
            os.killpg(child.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass

    signal.signal(signal.SIGTERM, _terminate)
    signal.signal(signal.SIGINT, _terminate)

    assert child.stdin and child.stdout and child.stderr
    c2s = FrameSplitter(log, "c2s")
    s2c = FrameSplitter(log, "s2c")

    def stdin_pump() -> None:
        _pump(sys.stdin.fileno(), child.stdin, c2s)  # type: ignore[arg-type]
        log.write("stdin_eof")
        try:
            child.stdin.close()  # type: ignore[union-attr]
        except OSError:
            pass

    threads = [
        threading.Thread(target=stdin_pump, daemon=True),
        threading.Thread(target=_pump, args=(child.stdout.fileno(), sys.stdout.fileno(), s2c), daemon=True),
        threading.Thread(target=_pump, args=(child.stderr.fileno(), sys.stderr.fileno(), None, log), daemon=True),
    ]
    for thread in threads:
        thread.start()

    code = child.wait()
    threads[1].join(timeout=2)
    threads[2].join(timeout=2)
    log.write("process_exit", exit_code=code, duration_ms=int((time.monotonic() - started) * 1000))
    log.close()
    return code if code >= 0 else 128 - code


if __name__ == "__main__":
    sys.exit(main())
