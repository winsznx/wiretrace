"""Reference trial: the official MCP Python SDK client calls the approved tool once."""

from __future__ import annotations

from importlib import metadata
from pathlib import Path
from typing import Any

import anyio
from mcp import Client
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.types import Implementation

from .classify import SideFacts
from .contracts import ProbeSpec, ServerConfig
from .workspace import TrialWorkspace


def sdk_version() -> str:
    return metadata.version("mcp")


async def run_reference(
    ws: TrialWorkspace, server: ServerConfig, probe: ProbeSpec, env: dict[str, str]
) -> tuple[SideFacts, dict[str, Any]]:
    """Execute the probe. Returns side facts and client-visible details (never raw secrets)."""
    facts = SideFacts()
    details: dict[str, Any] = {}
    if server.transport != "stdio":
        facts.client_error = "the reference runner currently observes stdio servers only"
        facts.client_error_type = "unsupported_transport"
        return facts, details

    argv = ws.observer_argv(server, cwd=None)
    cwd = server.cwd or str(ws.root)
    params = StdioServerParameters(command=argv[0], args=argv[1:], env=env, cwd=cwd)
    errlog_path = ws.root / "reference-client-stderr.log"
    deadline_s = probe.timeout_ms / 1000

    with Path(errlog_path).open("w", encoding="utf-8") as errlog:  # noqa: ASYNC230 - local temp file
        try:
            with anyio.fail_after(deadline_s):
                async with Client(
                    stdio_client(params, errlog=errlog),
                    mode=probe.protocol_mode,
                    client_info=Implementation(name="wiretrace-reference", version="0.1.0"),
                    read_timeout_seconds=deadline_s,
                    cache=None,
                ) as client:
                    facts.protocol_version = client.protocol_version
                    info = client.server_info
                    details["server_info"] = info.model_dump(mode="json") if info else None
                    details["protocol_version"] = client.protocol_version
                    tools = await client.list_tools()
                    details["tool_names"] = [t.name for t in tools.tools][:200]
                    result = await client.call_tool(probe.tool, probe.arguments)
                    details["is_error"] = bool(result.is_error)
        except TimeoutError:
            facts.timed_out = True
            facts.notes.append(f"reference trial exceeded {probe.timeout_ms} ms")
        except Exception as exc:  # noqa: BLE001 - classification needs every client failure
            facts.client_error = f"{type(exc).__name__}: {exc}"[:2000]
            facts.client_error_type = type(exc).__name__
    return facts, details
