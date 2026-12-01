"""Paired trials, baselines and the oracle.

A pair is one reference trial and one Kiro trial with fresh server instances and the same
probe. A baseline repeats pairs; it is stable only when every repetition agrees.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from pydantic import BaseModel

from .compare import Comparison, compare
from .contracts import (
    FailureSignature,
    OracleOutcome,
    Outcome,
    ProbeSpec,
    ServerConfig,
    TrialCode,
)
from .trial import TrialContext, TrialOutput, run_trial

ProgressFn = Callable[[str, dict[str, Any]], Awaitable[None]]


async def _noop(_kind: str, _data: dict[str, Any]) -> None:
    return None


class Pair(BaseModel):
    index: int
    reference: Any  # TrialOutput (dataclass); kept as Any for pydantic
    kiro: Any
    comparison: Comparison

    @property
    def ref_out(self) -> TrialOutput:
        return self.reference

    @property
    def kiro_out(self) -> TrialOutput:
        return self.kiro

    def key(self, probe: ProbeSpec) -> tuple[str, str, str | None, str | None]:
        r, k = self.ref_out.trial.result, self.kiro_out.trial.result
        rs, ks = r.signature(probe), k.signature(probe)
        return (r.code.value, k.code.value, rs.key() if rs else None, ks.key() if ks else None)


class Baseline(BaseModel):
    pairs: list[Pair]
    stable: bool
    outcome: Outcome
    target_signature: FailureSignature | None
    summary: str


async def run_pair(
    index: int, server: ServerConfig, probe: ProbeSpec, ctx: TrialContext, progress: ProgressFn = _noop
) -> Pair:
    await progress("trial.started", {"pair": index, "side": "reference"})
    reference = await run_trial("reference", server, probe, ctx)
    await progress("trial.finished", {"pair": index, "side": "reference", "trial": reference})
    await progress("trial.started", {"pair": index, "side": "kiro"})
    kiro = await run_trial("kiro", server, probe, ctx)
    await progress("trial.finished", {"pair": index, "side": "kiro", "trial": kiro})
    comparison = compare(reference.trial, kiro.trial)
    return Pair(index=index, reference=reference, kiro=kiro, comparison=comparison)


def classify_pair(pair: Pair, probe: ProbeSpec) -> tuple[Outcome, FailureSignature | None]:
    r, k = pair.ref_out.trial.result, pair.kiro_out.trial.result
    if TrialCode.CANCELLED in (r.code, k.code):
        return Outcome.CANCELLED, None
    if TrialCode.UNRESOLVED in (r.code, k.code):
        return Outcome.INCONCLUSIVE, None
    if r.code is TrialCode.PASS and k.code is TrialCode.PASS:
        return Outcome.BOTH_PASSED, None
    if r.code is TrialCode.PASS and k.code is TrialCode.FAIL:
        return Outcome.FAILURE_REPRODUCED, k.signature(probe)
    if r.code is TrialCode.FAIL and k.code is TrialCode.PASS:
        return Outcome.CLIENT_DIVERGENCE, r.signature(probe)
    return Outcome.BOTH_FAILED, None


async def run_baseline(
    server: ServerConfig,
    probe: ProbeSpec,
    ctx: TrialContext,
    repetitions: int = 2,
    progress: ProgressFn = _noop,
    start_index: int = 0,
) -> Baseline:
    pairs: list[Pair] = []
    for i in range(repetitions):
        pairs.append(await run_pair(start_index + i, server, probe, ctx, progress))
    keys = {p.key(probe) for p in pairs}
    if len(keys) > 1 and repetitions == 2:
        pairs.append(await run_pair(start_index + repetitions, server, probe, ctx, progress))
        keys = {p.key(probe) for p in pairs}
    stable = len(keys) == 1
    outcomes = [classify_pair(p, probe) for p in pairs]
    outcome, signature = outcomes[0]
    if not stable:
        summary = (f"Unstable baseline: {len(pairs)} paired comparisons did not agree. "
                   "A fresh stable set is required before reduction.")
        return Baseline(pairs=pairs, stable=False, outcome=Outcome.INCONCLUSIVE, target_signature=None,
                        summary=summary)
    first = pairs[0].comparison.first_divergence
    stage_text = f"Divergence observed at {first.stage}." if first else "No stage-level divergence observed."
    summaries = {
        Outcome.FAILURE_REPRODUCED: f"Kiro failed and the reference client passed in {len(pairs)}/{len(pairs)} "
                                    f"paired comparisons. {stage_text}",
        Outcome.CLIENT_DIVERGENCE: f"The reference client failed and Kiro passed in {len(pairs)}/{len(pairs)} "
                                   f"paired comparisons. {stage_text}",
        Outcome.BOTH_PASSED: f"Both clients completed the probe in {len(pairs)}/{len(pairs)} paired comparisons.",
        Outcome.BOTH_FAILED: f"Both clients failed in {len(pairs)}/{len(pairs)} paired comparisons. "
                             "This points at the server or a shared condition, not a client difference.",
        Outcome.INCONCLUSIVE: "At least one client did not produce enough evidence. The comparison is inconclusive.",
        Outcome.CANCELLED: "Cancelled.",
    }
    return Baseline(pairs=pairs, stable=True, outcome=outcome, target_signature=signature,
                    summary=summaries.get(outcome, outcome.value))


class OracleVerdict(BaseModel):
    outcome: OracleOutcome
    pairs: list[Pair]
    reason: str


async def oracle(
    candidate: ServerConfig,
    probe: ProbeSpec,
    target: FailureSignature,
    ctx: TrialContext,
    repetitions: int = 2,
    progress: ProgressFn = _noop,
    start_index: int = 0,
) -> OracleVerdict:
    """TARGET_FAIL only when every repetition reproduces the exact target signature with a passing reference."""
    pairs: list[Pair] = []
    verdicts: list[OracleOutcome] = []
    for i in range(repetitions):
        pair = await run_pair(start_index + i, candidate, probe, ctx, progress)
        pairs.append(pair)
        r, k = pair.ref_out.trial.result, pair.kiro_out.trial.result
        sig = k.signature(probe)
        if r.code is TrialCode.PASS and k.code is TrialCode.FAIL and sig is not None and sig.key() == target.key():
            verdicts.append(OracleOutcome.TARGET_FAIL)
        elif r.code is TrialCode.PASS and k.code is TrialCode.PASS:
            verdicts.append(OracleOutcome.PASS)
        elif TrialCode.UNRESOLVED in (r.code, k.code) or TrialCode.CANCELLED in (r.code, k.code):
            verdicts.append(OracleOutcome.UNRESOLVED)
        else:
            verdicts.append(OracleOutcome.OTHER_FAIL)
        if verdicts[-1] is OracleOutcome.UNRESOLVED:
            break
    unique = set(verdicts)
    if len(unique) == 1 and len(verdicts) == repetitions:
        outcome = verdicts[0]
        reason = f"{repetitions}/{repetitions} repetitions agreed: {outcome.value}"
    else:
        outcome = OracleOutcome.UNRESOLVED
        reason = f"repetitions disagreed or were unresolved: {[v.value for v in verdicts]}"
    return OracleVerdict(outcome=outcome, pairs=pairs, reason=reason)
