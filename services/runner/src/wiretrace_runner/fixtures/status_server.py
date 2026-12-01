"""Controlled fixture: a read-only status server with configurable startup and data conditions.

    python -m wiretrace_runner.fixtures.status_server [--startup-delay-ms N] [--data-file PATH]
                                                       [--mode ok|tool-error] [--label TEXT]

Conditions it can create, each with a real client:
- slow startup (sleeps before serving), the condition behind connection timeout failures
- a data file resolved relative to the working directory, the condition behind cwd differences
- a tool that always returns an error result, a shared server failure
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from mcp.server.mcpserver import MCPServer

FIXTURE_VERSION = "1.0.0"


def build(args: argparse.Namespace) -> MCPServer:
    server: MCPServer = MCPServer(name="wiretrace-status-fixture", version=FIXTURE_VERSION)

    @server.tool(description="Return the fixture status. Read-only.")
    def get_status() -> str:
        if args.mode == "tool-error":
            raise RuntimeError("status backend unavailable (controlled fixture condition)")
        payload: dict[str, object] = {"status": "ok", "fixture": "wiretrace-status", "label": args.label}
        if args.data_file:
            path = Path(args.data_file)
            try:
                payload["data"] = json.loads(path.read_text(encoding="utf-8"))
            except FileNotFoundError as exc:
                raise RuntimeError(f"data file not found: {args.data_file} (cwd {os.getcwd()})") from exc
        return json.dumps(payload, sort_keys=True)

    return server


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="wiretrace-status-fixture")
    parser.add_argument("--startup-delay-ms", type=int, default=0)
    parser.add_argument("--data-file", default=None)
    parser.add_argument("--mode", choices=["ok", "tool-error"], default="ok")
    parser.add_argument("--label", default="default")
    args, _unknown = parser.parse_known_args(argv)
    if args.startup_delay_ms > 0:
        print(f"fixture: delaying startup {args.startup_delay_ms} ms", file=sys.stderr, flush=True)
        time.sleep(args.startup_delay_ms / 1000)
    build(args).run("stdio")


if __name__ == "__main__":
    main()
