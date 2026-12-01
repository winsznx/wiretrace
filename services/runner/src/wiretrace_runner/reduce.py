"""Target-preserving configuration reduction (ddmin-inspired) over an allowlist of atoms.

Only atoms declared removable can be removed. Credentials (secret references), the command,
the URL and transport are never atoms. A candidate is accepted only when the oracle returns
TARGET_FAIL; UNRESOLVED and OTHER_FAIL never count as preserving the failure.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel

from .canonical import content_hash
from .contracts import SECRET_REF, OracleOutcome, ServerConfig


class Atom(BaseModel):
    id: str
    kind: Literal["env", "arg_group", "timeout", "disabled_tool", "auto_approve", "extra"]
    pointer: str
    label: str
    arg_indices: list[int] = []


def extract_atoms(server: ServerConfig, optional_arg_groups: Sequence[Sequence[int]] = ()) -> list[Atom]:
    """Removable atoms in deterministic order. Secret-bearing entries are never atoms."""
    atoms: list[Atom] = []
    for key in sorted(server.env):
        if SECRET_REF.match(server.env[key]):
            continue
        atoms.append(Atom(id=f"env:{key}", kind="env", pointer=f"/env/{key}", label=f"env {key}"))
    if server.timeout is not None:
        atoms.append(Atom(id="timeout", kind="timeout", pointer="/timeout", label=f"timeout {server.timeout} ms"))
    for tool in sorted(server.disabled_tools):
        atoms.append(Atom(id=f"disabled_tool:{tool}", kind="disabled_tool", pointer="/disabledTools",
                          label=f"disabledTools {tool}"))
    for tool in sorted(server.auto_approve):
        atoms.append(Atom(id=f"auto_approve:{tool}", kind="auto_approve", pointer="/autoApprove",
                          label=f"autoApprove {tool}"))
    for key in sorted(server.extras):
        atoms.append(Atom(id=f"extra:{key}", kind="extra", pointer=f"/{key}", label=f"field {key}"))
    seen: set[int] = set()
    for group in optional_arg_groups:
        idx = sorted(set(group))
        if not idx or any(i < 0 or i >= len(server.args) or i in seen for i in idx):
            raise ValueError(f"invalid optional argument group {list(group)}")
        seen.update(idx)
        text = " ".join(server.args[i] for i in idx)
        atoms.append(Atom(id=f"args:{','.join(map(str, idx))}", kind="arg_group", pointer="/args",
                          label=f"args {text}", arg_indices=idx))
    return atoms


def apply_removal(server: ServerConfig, atoms: Sequence[Atom], keep: set[str]) -> ServerConfig:
    """Return a copy of `server` with every atom not in `keep` removed."""
    data = server.model_dump()
    drop = [a for a in atoms if a.id not in keep]
    drop_args: set[int] = set()
    for atom in drop:
        if atom.kind == "env":
            data["env"].pop(atom.id.split(":", 1)[1], None)
        elif atom.kind == "timeout":
            data["timeout"] = None
        elif atom.kind == "disabled_tool":
            data["disabled_tools"] = [t for t in data["disabled_tools"] if t != atom.id.split(":", 1)[1]]
        elif atom.kind == "auto_approve":
            data["auto_approve"] = [t for t in data["auto_approve"] if t != atom.id.split(":", 1)[1]]
        elif atom.kind == "extra":
            data["extras"].pop(atom.id.split(":", 1)[1], None)
        elif atom.kind == "arg_group":
            drop_args.update(atom.arg_indices)
    if drop_args:
        data["args"] = [a for i, a in enumerate(data["args"]) if i not in drop_args]
    return ServerConfig.model_validate(data)


OracleFn = Callable[[ServerConfig, str], Awaitable[OracleOutcome]]
MinimalityStatus = Literal["1_minimal_for_declared_atoms", "reduced_not_proven_minimal", "not_reduced"]


@dataclass
class ReductionStep:
    candidate_atoms: list[str]
    candidate_hash: str
    outcome: str
    cached: bool
    phase: Literal["ddmin", "single_removal", "confirm"]


@dataclass
class ReductionResult:
    original_atoms: list[str]
    final_atoms: list[str]
    final_config: ServerConfig
    status: MinimalityStatus
    reason: str
    tests_attempted: int = 0
    tests_completed: int = 0
    unresolved: int = 0
    cache_hits: int = 0
    budget_exhausted: bool = False
    steps: list[ReductionStep] = field(default_factory=list)
    unresolved_removals: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "original_atoms": self.original_atoms,
            "final_atoms": self.final_atoms,
            "removed_count": len(self.original_atoms) - len(self.final_atoms),
            "original_count": len(self.original_atoms),
            "status": self.status,
            "reason": self.reason,
            "tests_attempted": self.tests_attempted,
            "tests_completed": self.tests_completed,
            "unresolved": self.unresolved,
            "cache_hits": self.cache_hits,
            "budget_exhausted": self.budget_exhausted,
            "unresolved_removals": self.unresolved_removals,
            "steps": [s.__dict__ for s in self.steps],
        }


def _split(items: list[str], n: int) -> list[list[str]]:
    size, rem = divmod(len(items), n)
    out: list[list[str]] = []
    start = 0
    for i in range(n):
        end = start + size + (1 if i < rem else 0)
        if end > start:
            out.append(items[start:end])
        start = end
    return out


async def reduce_config(
    server: ServerConfig,
    atoms: Sequence[Atom],
    oracle: OracleFn,
    budget: int,
    on_step: Callable[[ReductionStep], Awaitable[None]] | None = None,
) -> ReductionResult:
    """Reduce `server` while the oracle keeps returning TARGET_FAIL.

    `budget` bounds oracle evaluations (cache hits are free). Requires the caller to have
    already established a stable TARGET_FAIL baseline on the original configuration.
    """
    order = [a.id for a in atoms]
    cache: dict[str, OracleOutcome] = {}
    result = ReductionResult(original_atoms=list(order), final_atoms=list(order), final_config=server,
                             status="not_reduced", reason="")

    async def test(keep: list[str], phase: Literal["ddmin", "single_removal", "confirm"]) -> OracleOutcome | None:
        candidate = apply_removal(server, atoms, set(keep))
        key = content_hash({"config": candidate.fingerprint(), "keep": sorted(keep)})
        if key in cache and phase != "confirm":
            result.cache_hits += 1
            step = ReductionStep(sorted(keep), key, cache[key].value, True, phase)
            result.steps.append(step)
            if on_step:
                await on_step(step)
            return cache[key]
        if result.tests_attempted >= budget:
            result.budget_exhausted = True
            return None
        result.tests_attempted += 1
        outcome = await oracle(candidate, key)
        result.tests_completed += 1
        if outcome is OracleOutcome.UNRESOLVED:
            result.unresolved += 1
        cache[key] = outcome
        step = ReductionStep(sorted(keep), key, outcome.value, False, phase)
        result.steps.append(step)
        if on_step:
            await on_step(step)
        return outcome

    current = list(order)
    n = 2
    while len(current) >= 2 and not result.budget_exhausted:
        reduced = False
        for chunk in _split(current, min(n, len(current))):
            keep = [a for a in current if a not in chunk]
            outcome = await test(keep, "ddmin")
            if outcome is None:
                break
            if outcome is OracleOutcome.TARGET_FAIL:
                current = keep
                n = max(n - 1, 2)
                reduced = True
                break
        if result.budget_exhausted:
            break
        if not reduced:
            if n >= len(current):
                break
            n = min(len(current), n * 2)
    if len(current) == 1 and not result.budget_exhausted:
        outcome = await test([], "ddmin")
        if outcome is OracleOutcome.TARGET_FAIL:
            current = []

    # Single-removal check over the remaining atoms.
    proven = not result.budget_exhausted
    for atom_id in list(current):
        if result.budget_exhausted:
            proven = False
            break
        keep = [a for a in current if a != atom_id]
        outcome = await test(keep, "single_removal")
        if outcome is None:
            proven = False
            break
        if outcome is OracleOutcome.TARGET_FAIL:
            current = keep
        elif outcome is OracleOutcome.UNRESOLVED:
            proven = False
            result.unresolved_removals.append(atom_id)

    final_config = apply_removal(server, atoms, set(current))
    result.final_atoms = current
    result.final_config = final_config
    if current == order:
        result.status = "not_reduced"
        result.reason = "no removal preserved the target failure"
        if proven:
            result.status = "1_minimal_for_declared_atoms"
            result.reason = "every single removal was tested; none preserved the target failure"
    elif proven:
        result.status = "1_minimal_for_declared_atoms"
        result.reason = "every remaining single removal was tested and none preserved the target failure"
    else:
        result.status = "reduced_not_proven_minimal"
        if result.budget_exhausted:
            result.reason = "budget reached before every single removal was tested"
        else:
            result.reason = f"unresolved single removals: {', '.join(result.unresolved_removals)}"
    return result
