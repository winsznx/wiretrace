"""Tests for the skills fixture server (requirements 2.1 and 2.2).

Connects the official SDK client in modern mode to the in-process server,
verifies the extension declaration, and exercises skills/list, skills/get
and resources/read end-to-end.
"""

from __future__ import annotations

import hashlib
from typing import Any

import pytest
from mcp import Client
from mcp.shared.exceptions import MCPError
from mcp_types import Request as _Request
from mcp_types import RequestParams
from pydantic import Field, TypeAdapter
from wiretrace_runner.fixtures.skills_server import (
    _SKILL_BYTES,
    _SKILL_DIGEST,
    _SKILL_SIZE,
    SKILL_URI,
    build,
)

# ---------------------------------------------------------------------------
# Custom request types for skills/list and skills/get
# ---------------------------------------------------------------------------

class SkillsListParams(RequestParams):
    pass


class SkillsGetParams(RequestParams):
    uri: str = Field(..., description="URI of the skill to retrieve")


_DictAdapter: TypeAdapter[dict[str, Any]] = TypeAdapter(dict[str, Any])


class _SkillsListRequest(_Request[SkillsListParams, str]):
    method: str = "skills/list"
    params: SkillsListParams = SkillsListParams()


class _SkillsGetRequest(_Request[SkillsGetParams, str]):
    method: str = "skills/get"
    params: SkillsGetParams


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def server():
    return build()


# ---------------------------------------------------------------------------
# Test 2.1: extension declared; list, get and read round-trip with digest+size
# ---------------------------------------------------------------------------

async def test_extension_and_skills_round_trip(server):
    """Extension is declared; skills/list and skills/get return expected shapes;
    resources/read returns bytes whose SHA-256 matches the advertised digest and
    whose length matches the advertised size."""
    async with Client(server) as client:
        # --- Extension declared in server capabilities ---
        caps = client.server_capabilities
        assert caps.extensions is not None, "server must declare extensions"
        assert "io.modelcontextprotocol/skills" in caps.extensions, (
            "server must declare io.modelcontextprotocol/skills extension"
        )
        # settings must be {} (no directory reading)
        assert caps.extensions["io.modelcontextprotocol/skills"] == {}, (
            "skills extension settings must be empty dict"
        )

        # --- resources capability must be declared ---
        assert caps.resources is not None, "server must declare resources capability"

        # --- skills/list ---
        list_result: dict[str, Any] = await client.session.send_request(
            _SkillsListRequest(),
            _DictAdapter,
        )
        assert list_result["resultType"] == "complete"
        assert "ttlMs" in list_result
        assert list_result["cacheScope"] == "public"
        skills = list_result["skills"]
        assert len(skills) == 1
        entry = skills[0]
        assert entry["uri"] == SKILL_URI

        # Frontmatter must have name and description
        fm = entry["frontmatter"]
        assert fm["name"] == "wiretrace-probe-check"
        assert "description" in fm

        # Resources manifest must list SKILL.md with uri, digest, size
        resources_manifest = entry["resources"]
        assert len(resources_manifest) == 1
        res_meta = resources_manifest[0]
        assert res_meta["uri"] == SKILL_URI
        assert res_meta["digest"] == _SKILL_DIGEST
        assert res_meta["size"] == _SKILL_SIZE

        # --- skills/get ---
        get_result: dict[str, Any] = await client.session.send_request(
            _SkillsGetRequest(params=SkillsGetParams(uri=SKILL_URI)),
            _DictAdapter,
        )
        assert get_result["resultType"] == "complete"
        assert get_result["skill"]["uri"] == SKILL_URI
        assert get_result["skill"]["resources"][0]["digest"] == _SKILL_DIGEST
        assert get_result["skill"]["resources"][0]["size"] == _SKILL_SIZE

        # --- resources/read: digest and size match ---
        read_result = await client.read_resource(SKILL_URI)
        contents = read_result.contents
        assert len(contents) == 1
        content = contents[0]
        # text content
        assert hasattr(content, "text"), "resource must be served as text"
        served_bytes = content.text.encode("utf-8")
        assert served_bytes == _SKILL_BYTES, "served bytes must equal the constant"

        actual_digest = "sha256:" + hashlib.sha256(served_bytes).hexdigest()
        assert actual_digest == _SKILL_DIGEST, (
            f"digest mismatch: got {actual_digest}, want {_SKILL_DIGEST}"
        )
        assert len(served_bytes) == _SKILL_SIZE, (
            f"size mismatch: got {len(served_bytes)}, want {_SKILL_SIZE}"
        )
        assert content.mime_type == "text/markdown"


# ---------------------------------------------------------------------------
# Test 2.2: skills/get for an unknown URI returns an error
# ---------------------------------------------------------------------------

async def test_skills_get_unknown_uri_returns_error(server):
    """skills/get for a URI the server does not know must return a JSON-RPC error."""
    async with Client(server) as client:
        with pytest.raises(MCPError) as exc_info:
            await client.session.send_request(
                _SkillsGetRequest(
                    params=SkillsGetParams(uri="skill://does-not-exist/SKILL.md")
                ),
                dict,
            )
        # MCPError should carry an error code (INVALID_PARAMS = -32602)
        assert exc_info.value.code == -32602, (
            f"expected INVALID_PARAMS (-32602), got {exc_info.value.code}"
        )
