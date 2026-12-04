"""Stage-aligned comparison of two trials.

Traces are aligned by comparable stage, never by timestamp or JSON-RPC id. The legacy
`initialize` handshake and the modern `server/discover` probe are both mapped to the
comparable `handshake` stage, and the protocol era difference is reported as an
explanatory variable rather than as a divergence.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from .contracts import TraceEvent, Trial

COMPARABLE_STAGES: tuple[str, ...] = (
    "process_start",
    "transport_ready",
    "handshake",
    "list",
    "invoke",
    "response",
    "close",
)

StageStatus = Literal["ok", "error", "incomplete", "not_observed"]

_STAGE_MAP = {"legacy_initialize": "handshake", "discovery": "handshake", "capability": None, "auth": None}


def comparable_stage(stage: str) -> str | None:
    if stage in _STAGE_MAP:
        return _STAGE_MAP[stage]
    return stage if stage in COMPARABLE_STAGES else None


class StageView(BaseModel):
    stage: str
    status: StageStatus
    event_seqs: list[int]
    summary: str


class Divergence(BaseModel):
    stage: str
    reference: StageView
    kiro: StageView
    explanation: str


class Comparison(BaseModel):
    reference_stages: list[StageView]
    kiro_stages: list[StageView]
    first_divergence: Divergence | None
    explanatory: list[str]


def _recovered(stage: str, events: list[TraceEvent]) -> bool:
    """A client may try both protocol eras. An accepted reply after the last rejected one is a completed handshake."""
    if stage != "handshake":
        return False
    last_error = max(i for i, e in enumerate(events) if e.status == "error")
    return any(e.direction == "s2c" and e.status == "ok" for e in events[last_error + 1:])


def _stage_views(events: list[TraceEvent]) -> dict[str, StageView]:
    grouped: dict[str, list[TraceEvent]] = {s: [] for s in COMPARABLE_STAGES}
    for event in events:
        if event.source == "server_log":
            continue
        stage = comparable_stage(event.stage)
        if stage:
            grouped[stage].append(event)
    views: dict[str, StageView] = {}
    for stage, items in grouped.items():
        observed = [e for e in items if e.observed or e.source == "derived"]
        if not observed:
            views[stage] = StageView(stage=stage, status="not_observed", event_seqs=[], summary="Not observed")
            continue
        if any(e.status == "error" for e in observed) and not _recovered(stage, observed):
            status: StageStatus = "error"
        else:
            requests = sum(1 for e in observed if e.direction == "c2s" and e.method and e.jsonrpc_id is not None)
            responses = sum(1 for e in observed
                            if e.direction == "s2c" and e.method and e.summary.startswith("response"))
            if stage in ("handshake", "list", "invoke") and requests > responses and stage != "invoke":
                status = "incomplete"
            else:
                status = "ok"
        summary = "; ".join(dict.fromkeys(e.summary for e in observed))[:300]
        views[stage] = StageView(stage=stage, status=status, event_seqs=[e.seq for e in observed], summary=summary)
    if views["invoke"].status == "ok" and views["response"].status == "not_observed":
        views["invoke"] = views["invoke"].model_copy(update={"status": "incomplete"})
    return views


def compare(reference: Trial, kiro: Trial) -> Comparison:
    ref = _stage_views(reference.events)
    kir = _stage_views(kiro.events)
    explanatory: list[str] = []
    ref_era, kiro_era = reference.result.protocol_era, kiro.result.protocol_era
    if ref_era != kiro_era and "unknown" not in (ref_era, kiro_era):
        explanatory.append(f"protocol era differs: reference {ref_era}, Kiro {kiro_era}")
    first: Divergence | None = None
    for side_name, trial in (("reference", reference), ("Kiro", kiro)):
        if not any(e.observed for e in trial.events):
            explanatory.append(f"{side_name} trial produced no observations: {trial.result.reason}")
    if any("produced no observations" in note for note in explanatory):
        return Comparison(reference_stages=[ref[s] for s in COMPARABLE_STAGES],
                          kiro_stages=[kir[s] for s in COMPARABLE_STAGES], first_divergence=None,
                          explanatory=explanatory)
    for stage in COMPARABLE_STAGES:
        a, b = ref[stage], kir[stage]
        if stage == "close":
            continue
        if a.status == b.status:
            continue
        if "not_observed" in (a.status, b.status):
            observed_side = "reference" if b.status == "not_observed" else "Kiro"
            missing_side = "Kiro" if observed_side == "reference" else "reference"
            missing_view = b if missing_side == "Kiro" else a
            if missing_view.status == "not_observed" and first is None:
                first = Divergence(
                    stage=stage, reference=a, kiro=b,
                    explanation=(f"{observed_side} reached {stage}; "
                                 f"{missing_side} did not reach it in the observed trace"),
                )
                break
            continue
        first = Divergence(
            stage=stage, reference=a, kiro=b,
            explanation=f"at {stage}: reference {a.status}, Kiro {b.status}",
        )
        break
    return Comparison(
        reference_stages=[ref[s] for s in COMPARABLE_STAGES],
        kiro_stages=[kir[s] for s in COMPARABLE_STAGES],
        first_divergence=first,
        explanatory=explanatory,
    )
