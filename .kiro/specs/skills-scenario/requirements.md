# Requirements: server-supplied skills scenario

## Introduction

Kiro CLI 3.7 and later discovers skills from MCP servers that declare the `io.modelcontextprotocol/skills`
extension (SEP-2640, Final), lists them under a namespaced handle `mcp/<server>::<name>`, and asks for
permission before loading one. Wiretrace needs a small, harmless fixture server that serves one skill so a
controlled scenario can observe discovery, denial and approved loading with the real Kiro CLI.

## Requirement 1: fixture server

**User story:** As a Wiretrace maintainer, I want an authored MCP server that serves one inert skill, so
that the skills path can be exercised with real clients and observed on the wire.

1. THE fixture SHALL be a stdio MCP server built on the official MCP Python SDK (`mcp==2.3.0`).
2. THE fixture SHALL declare the `resources` capability and the `io.modelcontextprotocol/skills`
   extension with settings `{}` (no directory reading) in its capabilities.
3. THE fixture SHALL serve exactly one skill, `wiretrace-probe-check`, whose `SKILL.md` has YAML
   frontmatter `name` and `description` and an inert body that tells the agent to call the server's
   read-only `get_status` tool once and report the result.
4. WHEN a client sends `skills/list` THE fixture SHALL return `resultType: "complete"`, `ttlMs`,
   `cacheScope`, and one entry with `uri`, `frontmatter` and a `resources` manifest listing every file
   with `uri`, `digest` (`sha256:<hex>` of the exact bytes) and `size`.
5. WHEN a client sends `skills/get` with that URI THE fixture SHALL return the same entry under
   `skill`; for any other URI it SHALL return a JSON-RPC error.
6. WHEN a client sends `resources/read` for `skill://wiretrace-probe-check/SKILL.md` THE fixture SHALL
   return the exact bytes whose digest it advertised, as text with mime type `text/markdown`.
7. THE fixture SHALL also expose the same read-only `get_status` tool as the status fixture.
8. THE fixture SHALL run as `wiretrace-skills-fixture` (console script) and as
   `python -m wiretrace_runner.fixtures.skills_server`.

## Requirement 2: tests

1. A test SHALL connect the official SDK client in modern mode, observe the extension in the server's
   capabilities, call `skills/list`, `skills/get` and `resources/read`, and verify that the SHA-256 of
   the read bytes equals the advertised digest and that the size matches.
2. A test SHALL verify that `skills/get` for an unknown URI returns an error.

## Requirement 3: scenario

1. THE catalog SHALL include a `skills-discovery` scenario labeled `controlled` that uses the fixture.
