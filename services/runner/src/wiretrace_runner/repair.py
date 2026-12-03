"""Structured repair proposals and repeated verification.

A repair is a list of structured edits against approved fields of one server entry. It is
bound to the precondition hash of the configuration it was proposed for. Verification runs
fresh original trials (the target failure must reproduce) and fresh repaired trials (both
clients must pass). A single disagreement leaves the repair unverified.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from .contracts import SECRET_REF, FailureSignature, OracleOutcome, ProbeSpec, ServerConfig
from .engine import Baseline, Pair, ProgressFn, _noop, oracle
from .trial import TrialContext

EDITABLE_FIELDS = {"timeout", "env", "args", "cwd", "disabled_tools", "auto_approve"}


class RepairEdit(BaseModel):
    op: Literal["set", "remove"]
    field: Literal["timeout", "env", "args", "cwd", "disabled_tools", "auto_approve"]
    key: str | None = Field(default=None, description="env key, or argument index for args")
    value: Any = None

    @model_validator(mode="after")
    def _check(self) -> RepairEdit:
        if self.field == "env" and not self.key:
            raise ValueError("env edits require a key")
        if self.field == "args" and (self.key is None or not self.key.isdigit()):
            raise ValueError("args edits require a numeric index key")
        if self.op == "set" and self.value is None:
            raise ValueError("set edits require a value")
        if self.field == "timeout" and self.op == "set" and not (isinstance(self.value, int) and 1 <= self.value
                                                                 <= 600_000):
            raise ValueError("timeout must be an integer between 1 and 600000 ms")
        return self


class RepairProposal(BaseModel):
    edits: list[RepairEdit] = Field(min_length=1, max_length=20)
    rationale: str = Field(min_length=1, max_length=2000)
    evidence_for: list[str] = Field(default_factory=list)
    evidence_against: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    expected_result: str = "Both clients pass the original probe"
    source: Literal["engine_rule", "crew_worker", "operator"] = "engine_rule"


class UnsafeRepair(ValueError):
    pass


def apply_edits(server: ServerConfig, edits: list[RepairEdit]) -> ServerConfig:
    data = server.model_dump()
    for edit in edits:
        if edit.field == "env":
            assert edit.key is not None
            current = data["env"].get(edit.key)
            if current is not None and SECRET_REF.match(current):
                raise UnsafeRepair(f"env {edit.key} holds a credential reference and cannot be edited by a repair")
            if edit.op == "remove":
                data["env"].pop(edit.key, None)
            else:
                if SECRET_REF.match(str(edit.value)):
                    raise UnsafeRepair("repairs cannot introduce credential references")
                data["env"][edit.key] = str(edit.value)
        elif edit.field == "args":
            assert edit.key is not None
            index = int(edit.key)
            if index >= len(data["args"]):
                raise UnsafeRepair(f"argument index {index} does not exist")
            if edit.op == "remove":
                data["args"].pop(index)
            else:
                data["args"][index] = str(edit.value)
        elif edit.field == "timeout":
            data["timeout"] = None if edit.op == "remove" else int(edit.value)
        elif edit.field == "cwd":
            data["cwd"] = None if edit.op == "remove" else str(edit.value)
        elif edit.field in ("disabled_tools", "auto_approve"):
            values = list(data[edit.field])
            if edit.op == "remove":
                values = [v for v in values if v != edit.value]
            elif edit.value not in values:
                values.append(str(edit.value))
            data[edit.field] = values
    repaired = ServerConfig.model_validate(data)
    if repaired.command != server.command or repaired.transport != server.transport or repaired.url != server.url:
        raise UnsafeRepair("repairs cannot change the command, transport or URL")
    return repaired


def unified_diff(before: ServerConfig, after: ServerConfig) -> str:
    import difflib
    import json

    a = json.dumps({before.name: before.to_kiro_entry()}, indent=2, sort_keys=True).splitlines()
    b = json.dumps({after.name: after.to_kiro_entry()}, indent=2, sort_keys=True).splitlines()
    return "\n".join(difflib.unified_diff(a, b, "mcp.json (original)", "mcp.json (proposed)", lineterm=""))


def propose_repairs(server: ServerConfig, baseline: Baseline) -> list[RepairProposal]:
    """Deterministic proposals derived from observed evidence. Crew workers can add more."""
    proposals: list[RepairProposal] = []
    sig = baseline.target_signature
    if sig is None or not baseline.pairs:
        return proposals
    pair = baseline.pairs[0]
    ref_ms = pair.ref_out.trial.result.duration_ms
    if sig.failure_class in ("mcp_startup_failed", "timeout") and sig.stage in ("handshake", "legacy_initialize",
                                                                                   "transport_ready", "discovery"):
        if server.timeout is not None:
            suggested = min(max(60_000, ref_ms * 3), 600_000)
            proposals.append(RepairProposal(
                edits=[RepairEdit(op="set", field="timeout", value=suggested)],
                rationale=(f"Kiro stopped waiting for the server at {sig.stage} while the configured connection "
                           f"timeout is {server.timeout} ms. The reference client completed the same probe in "
                           f"{ref_ms} ms with no connection timeout."),
                evidence_for=[f"Kiro {sig.failure_class} at {sig.stage}", f"reference trial duration {ref_ms} ms"],
                risks=["A longer timeout delays failure reporting for servers that never start."],
            ))
    if sig.failure_class == "tool_error" and "not found" in sig.error_pattern and server.cwd:
        for i, arg in enumerate(server.args):
            if arg and not arg.startswith("-") and "/" not in arg and "." in arg and i > 0:
                absolute = f"{server.cwd.rstrip('/')}/{arg}"
                proposals.append(RepairProposal(
                    edits=[RepairEdit(op="set", field="args", key=str(i), value=absolute)],
                    rationale=(f"The tool reported a missing file while the reference client launched the server "
                               f"from {server.cwd}. Kiro's mcp.json has no cwd field, so the relative path "
                               f"{arg!r} resolves elsewhere. An absolute path removes the dependency on cwd."),
                    evidence_for=["tool_error mentions a missing file", "reference passed with cwd set"],
                    risks=["The absolute path is specific to this machine."],
                ))
                break
    return proposals


class RepairVerification(BaseModel):
    verified: bool
    original_target_reproduced: int
    original_total: int
    repaired_both_passed: int
    repaired_total: int
    original_pairs: list[Pair]
    repaired_pairs: list[Pair]
    summary: str


async def verify_repair(
    original: ServerConfig,
    repaired: ServerConfig,
    probe: ProbeSpec,
    target: FailureSignature,
    ctx: TrialContext,
    repetitions: int = 2,
    progress: ProgressFn = _noop,
    start_index: int = 0,
) -> RepairVerification:
    orig = await oracle(original, probe, target, ctx, repetitions, progress, start_index)
    fixed = await oracle(repaired, probe, target, ctx, repetitions, progress, start_index + repetitions)
    reproduced = sum(1 for p in orig.pairs if _is_target(p, probe, target))
    passed = sum(1 for p in fixed.pairs if p.ref_out.trial.result.code.value == "PASS"
                 and p.kiro_out.trial.result.code.value == "PASS")
    verified = (orig.outcome is OracleOutcome.TARGET_FAIL and fixed.outcome is OracleOutcome.PASS
                and reproduced == repetitions and passed == repetitions)
    if verified:
        summary = (f"Repair verified in {passed}/{repetitions} repeated checks. Both clients passed the original probe "
                   f"in {passed}/{repetitions} fresh repaired comparisons. The original failure was reproduced in "
                   f"{reproduced}/{repetitions} comparisons under the same test conditions.")
    else:
        summary = (f"Repair not verified. Original failure reproduced in {reproduced}/{len(orig.pairs)}, repaired "
                   f"both-pass in {passed}/{len(fixed.pairs)}. Your original configuration is unchanged.")
    return RepairVerification(verified=verified, original_target_reproduced=reproduced, original_total=len(orig.pairs),
                              repaired_both_passed=passed, repaired_total=len(fixed.pairs),
                              original_pairs=orig.pairs, repaired_pairs=fixed.pairs, summary=summary)


def _is_target(pair: Pair, probe: ProbeSpec, target: FailureSignature) -> bool:
    r, k = pair.ref_out.trial.result, pair.kiro_out.trial.result
    sig = k.signature(probe)
    return r.code.value == "PASS" and sig is not None and sig.key() == target.key()
