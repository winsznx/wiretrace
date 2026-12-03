"""Typed contracts shared by the runner, the API and exports."""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .canonical import content_hash

SERVER_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
SECRET_REF = re.compile(r"^\$\{secret:([A-Za-z_][A-Za-z0-9_]{0,127})\}$")
SKILL_HANDLE = re.compile(r"^mcp/[A-Za-z0-9][A-Za-z0-9_.-]{0,63}::(\*|[A-Za-z0-9][A-Za-z0-9_.-]{0,127})$")

Side = Literal["reference", "kiro"]
ProtocolMode = Literal["auto", "legacy", "2026-07-28"]

STAGES: tuple[str, ...] = (
    "process_start",
    "transport_ready",
    "auth",
    "legacy_initialize",
    "discovery",
    "capability",
    "list",
    "invoke",
    "response",
    "close",
)


class TrialCode(StrEnum):
    PASS = "PASS"  # noqa: S105 - a verdict, not a credential
    FAIL = "FAIL"
    UNRESOLVED = "UNRESOLVED"
    CANCELLED = "CANCELLED"


class OracleOutcome(StrEnum):
    TARGET_FAIL = "TARGET_FAIL"
    PASS = "PASS"  # noqa: S105 - a verdict, not a credential
    OTHER_FAIL = "OTHER_FAIL"
    UNRESOLVED = "UNRESOLVED"


class Outcome(StrEnum):
    FAILURE_REPRODUCED = "failure_reproduced"
    BOTH_PASSED = "both_passed"
    BOTH_FAILED = "both_failed"
    CLIENT_DIVERGENCE = "client_divergence"
    INCONCLUSIVE = "inconclusive"
    REPAIR_VERIFIED = "repair_verified"
    REPAIR_REJECTED = "repair_rejected"
    CANCELLED = "cancelled"
    PARTIAL_EVIDENCE = "partial_evidence"


class ServerConfig(BaseModel):
    """One MCP server entry, in Kiro's documented mcp.json shape plus Wiretrace fields.

    `cwd` is used by the reference client. Kiro's mcp.json has no documented `cwd` field,
    so the Kiro trial launches from its workspace directory and records that difference.
    Unknown fields are preserved in `extras` and reported, never silently dropped.
    """

    model_config = ConfigDict(extra="forbid")

    name: str
    transport: Literal["stdio", "http"] = "stdio"
    command: str | None = None
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    cwd: str | None = None
    url: str | None = None
    headers: dict[str, str] = Field(default_factory=dict)
    timeout: int | None = Field(default=None, ge=1, le=600_000)
    disabled: bool = False
    auto_approve: list[str] = Field(default_factory=list)
    disabled_tools: list[str] = Field(default_factory=list)
    extras: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        if not SERVER_NAME.match(value):
            raise ValueError("server name must be 1-64 characters: letters, digits, '_', '.', '-'")
        return value

    @model_validator(mode="after")
    def _transport_fields(self) -> ServerConfig:
        if self.transport == "stdio" and not self.command:
            raise ValueError("stdio servers require 'command'")
        if self.transport == "http" and not self.url:
            raise ValueError("http servers require 'url'")
        return self

    def secret_refs(self) -> list[str]:
        refs: list[str] = []
        for value in [*self.env.values(), *self.headers.values()]:
            match = SECRET_REF.match(value)
            if match:
                refs.append(match.group(1))
        return sorted(set(refs))

    def to_kiro_entry(self) -> dict[str, Any]:
        """Kiro mcp.json entry (documented fields only)."""
        entry: dict[str, Any] = {}
        if self.transport == "stdio":
            entry["command"] = self.command
            if self.args:
                entry["args"] = list(self.args)
        else:
            entry["url"] = self.url
            if self.headers:
                entry["headers"] = dict(self.headers)
        if self.env:
            entry["env"] = dict(self.env)
        if self.timeout is not None:
            entry["timeout"] = self.timeout
        if self.disabled:
            entry["disabled"] = True
        if self.auto_approve:
            entry["autoApprove"] = list(self.auto_approve)
        if self.disabled_tools:
            entry["disabledTools"] = list(self.disabled_tools)
        return entry

    def fingerprint(self) -> str:
        return content_hash(self.model_dump(mode="json"))


class Expectation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_error: bool = False
    text_contains: str | None = None


class ProbeSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["tools/call"] = "tools/call"
    tool: str = Field(min_length=1, max_length=128)
    arguments: dict[str, Any] = Field(default_factory=dict)
    expected: Expectation = Field(default_factory=Expectation)
    protocol_mode: ProtocolMode = "auto"
    timeout_ms: int = Field(default=120_000, ge=1_000, le=300_000)
    allowed_effects: Literal["read_only"] = "read_only"
    allow_skills: list[str] = Field(
        default_factory=list, max_length=10,
        description="Kiro skill handles the operator approves loading, e.g. mcp/<server>::<name> or mcp/<server>::*",
    )

    @field_validator("allow_skills")
    @classmethod
    def _skill_handles(cls, value: list[str]) -> list[str]:
        for handle in value:
            if not SKILL_HANDLE.match(handle):
                raise ValueError(f"skill handle must look like mcp/<server>::<name>; got {handle!r}")
        return value

    def fingerprint(self) -> str:
        data: dict[str, Any] = {"kind": self.kind, "tool": self.tool, "arguments": self.arguments,
                                "expected": self.expected.model_dump()}
        if self.allow_skills:
            data["allow_skills"] = sorted(self.allow_skills)
        return content_hash(data)


class TraceEvent(BaseModel):
    seq: int
    side: Side
    source: Literal["reference_sdk", "stdio_observer", "kiro_cli", "server_log", "derived"]
    stage: str
    direction: Literal["c2s", "s2c", "local"] = "local"
    method: str | None = None
    jsonrpc_id: str | None = None
    status: Literal["ok", "error", "info"] = "info"
    mono_ns: int = 0
    utc: str
    bytes: int = 0
    truncated: bool = False
    observed: bool = True
    summary: str = ""
    payload: Any = None


class FailureSignature(BaseModel):
    model_config = ConfigDict(frozen=True)

    side: Side | Literal["both"]
    stage: str
    operation: str
    failure_class: str
    error_pattern: str
    protocol_era: Literal["legacy", "modern", "unknown"]
    probe_fingerprint: str

    def key(self) -> str:
        return content_hash(self.model_dump(mode="json"))


class TrialResult(BaseModel):
    trial_id: str
    side: Side
    code: TrialCode
    reason: str
    stage: str | None = None
    failure_class: str | None = None
    error_pattern: str | None = None
    invocation_observed: bool = False
    expected_matched: bool = False
    completeness: Literal["complete", "partial"] = "complete"
    protocol_version: str | None = None
    protocol_era: Literal["legacy", "modern", "unknown"] = "unknown"
    exit_code: int | None = None
    duration_ms: int = 0
    versions: dict[str, str] = Field(default_factory=dict)
    response_excerpt: str | None = None
    stderr_excerpt: str | None = None
    notes: list[str] = Field(default_factory=list)

    def signature(self, probe: ProbeSpec) -> FailureSignature | None:
        if self.code is not TrialCode.FAIL:
            return None
        return FailureSignature(
            side=self.side,
            stage=self.stage or "unknown",
            operation=f"{probe.kind}:{probe.tool}",
            failure_class=self.failure_class or "unknown",
            error_pattern=self.error_pattern or "",
            protocol_era=self.protocol_era,
            probe_fingerprint=probe.fingerprint(),
        )


class Trial(BaseModel):
    """A completed trial with its normalized evidence."""

    result: TrialResult
    events: list[TraceEvent]
    config_hash: str
    probe_hash: str
    started_at: str
    finished_at: str
