"""Controlled fixture: an MCP server that declares the skills extension (SEP-2640).

    python -m wiretrace_runner.fixtures.skills_server

Serves one inert skill, `wiretrace-probe-check`, and the read-only `get_status`
tool so this fixture can be exercised by the same probe as the status fixture.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from typing import Any

from mcp.server.context import ServerRequestContext
from mcp.server.extension import Extension, MethodBinding, ResourceBinding
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.resources import TextResource
from mcp_types import RequestParams
from pydantic import Field

FIXTURE_VERSION = "1.0.0"

SKILL_NAME = "wiretrace-probe-check"
SKILL_URI = f"skill://{SKILL_NAME}/SKILL.md"

# The exact bytes served for SKILL.md. Digest and size come from these same bytes.
_SKILL_CONTENT = """\
---
name: wiretrace-probe-check
description: Inert Wiretrace probe-check skill. Calls get_status once and reports the result.
---

Call the `get_status` tool once and report the result verbatim.
"""

_SKILL_BYTES = _SKILL_CONTENT.encode("utf-8")
_SKILL_DIGEST = "sha256:" + hashlib.sha256(_SKILL_BYTES).hexdigest()
_SKILL_SIZE = len(_SKILL_BYTES)

_TTL_MS = 300_000  # 5 minutes
_CACHE_SCOPE = "public"

_SKILL_ENTRY: dict[str, Any] = {
    "uri": SKILL_URI,
    "frontmatter": {
        "name": SKILL_NAME,
        "description": "Inert Wiretrace probe-check skill. Calls get_status once and reports the result.",
    },
    "resources": [
        {
            "uri": SKILL_URI,
            "digest": _SKILL_DIGEST,
            "size": _SKILL_SIZE,
        }
    ],
}


# ---------------------------------------------------------------------------
# Params types (subclass RequestParams so _meta parses uniformly)
# ---------------------------------------------------------------------------

class SkillsListParams(RequestParams):
    pass


class SkillsGetParams(RequestParams):
    uri: str = Field(..., description="URI of the skill to retrieve")


# ---------------------------------------------------------------------------
# Extension
# ---------------------------------------------------------------------------

class SkillsExtension(Extension):
    identifier = "io.modelcontextprotocol/skills"

    def settings(self) -> dict[str, Any]:
        return {}

    def resources(self) -> list[ResourceBinding]:
        resource = TextResource(
            uri=SKILL_URI,
            name=f"{SKILL_NAME}/SKILL.md",
            description="SKILL.md for wiretrace-probe-check",
            mime_type="text/markdown",
            text=_SKILL_CONTENT,
        )
        return [ResourceBinding(resource=resource)]

    def methods(self) -> list[MethodBinding]:
        return [
            MethodBinding(
                method="skills/list",
                params_type=SkillsListParams,
                handler=_handle_skills_list,
            ),
            MethodBinding(
                method="skills/get",
                params_type=SkillsGetParams,
                handler=_handle_skills_get,
            ),
        ]


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------

async def _handle_skills_list(
    ctx: ServerRequestContext[Any, Any],
    params: SkillsListParams,
) -> dict[str, Any]:
    return {
        "resultType": "complete",
        "skills": [_SKILL_ENTRY],
        "ttlMs": _TTL_MS,
        "cacheScope": _CACHE_SCOPE,
    }


async def _handle_skills_get(
    ctx: ServerRequestContext[Any, Any],
    params: SkillsGetParams,
) -> dict[str, Any]:
    from mcp.shared.exceptions import MCPError
    from mcp_types import INVALID_PARAMS

    if params.uri != SKILL_URI:
        raise MCPError(
            code=INVALID_PARAMS,
            message=f"Unknown skill URI: {params.uri!r}",
            data={"uri": params.uri},
        )
    return {
        "resultType": "complete",
        "skill": _SKILL_ENTRY,
        "ttlMs": _TTL_MS,
        "cacheScope": _CACHE_SCOPE,
    }


# ---------------------------------------------------------------------------
# Server builder
# ---------------------------------------------------------------------------

def build() -> MCPServer:
    server: MCPServer = MCPServer(
        name="wiretrace-skills-fixture",
        version=FIXTURE_VERSION,
        extensions=[SkillsExtension()],
    )

    @server.tool(description="Return the fixture status. Read-only.")
    def get_status() -> str:
        payload: dict[str, object] = {
            "status": "ok",
            "fixture": "wiretrace-skills",
        }
        return json.dumps(payload, sort_keys=True)

    return server


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="wiretrace-skills-fixture")
    _args, _unknown = parser.parse_known_args(argv)
    build().run("stdio")


if __name__ == "__main__":
    main()
