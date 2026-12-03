# Design: server-supplied skills scenario

## Protocol (SEP-2640, `io.modelcontextprotocol/skills`)

Source: https://modelcontextprotocol.io/extensions/skills/overview

- Capability: `capabilities.extensions["io.modelcontextprotocol/skills"] = {}` plus `capabilities.resources`.
- `skills/list` result: `{ "resultType": "complete", "skills": [Entry], "ttlMs": <int>, "cacheScope": "public" }`.
- Entry: `{ "uri": "skill://<name>/SKILL.md", "frontmatter": {...all YAML fields...},
  "resources": [ { "uri": ..., "digest": "sha256:<hex>", "size": <bytes> } ] }`.
- `skills/get` params `{ "uri": ... }`, result `{ "resultType": "complete", "skill": Entry, "ttlMs", "cacheScope" }`.
- Skill files are read with standard `resources/read`. Reading does not activate a skill; the host decides.

## SDK mapping (mcp 2.3.0)

`mcp.server.extension.Extension` is the supported extension point:

- `identifier = "io.modelcontextprotocol/skills"`; `settings()` returns `{}`.
- `methods()` returns two `MethodBinding`s, for `skills/list` and `skills/get`. Each `params_type` subclasses
  the SDK's `RequestParams` so `_meta` parses; handlers return plain dicts shaped as above.
- `resources()` returns a `ResourceBinding` for `skill://wiretrace-probe-check/SKILL.md` (a text resource with
  `mime_type="text/markdown"`), so `resources/list` and `resources/read` come from the server's own handlers.

The skill text lives in one module-level constant so the digest, size and served bytes come from the same
bytes. Digest is `sha256:` + hex of the UTF-8 encoding.

## Files

- `services/runner/src/wiretrace_runner/fixtures/skills_server.py`
- `services/runner/tests/test_skills_fixture.py`
- `services/runner/pyproject.toml`: console script `wiretrace-skills-fixture`
- `examples/catalog/scenarios.json`: `skills-discovery` scenario

## Kiro observation plan

Run the probe through Kiro with the fixture configured. The stdio observer records whether Kiro sends
`skills/list`, `skills/get` and `resources/read`. Loading requires permission; in headless runs the
default policy denies the load, which is the denial path. An approved run adds a `skill` permission rule
matching `mcp/<server>::*`.
