from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse
from wiretrace_runner.canonical import content_hash
from wiretrace_runner.contracts import ServerConfig
from wiretrace_runner.reduce import extract_atoms
from wiretrace_runner.repair import RepairEdit, apply_edits

from ..auth import Principal, current_principal
from ..core import ACTIVE, TERMINAL, audit, cancel_jobs, emit, enqueue, lock, now, transition
from ..db import get_db, session_factory
from ..errors import ApiError, conflict, envelope, forbidden, not_found
from ..idempotency import idempotent
from ..models import (
    Approval,
    Experiment,
    Investigation,
    Probe,
    Repair,
    RunEvent,
    Server,
    ServerRevision,
    TraceEventRow,
    Trial,
)
from ..schemas import (
    ApprovalBody,
    CreateInvestigationBody,
    ExperimentBody,
    ReduceBody,
    StartBody,
    experiment_out,
    investigation_out,
    repair_out,
    trace_out,
    trial_out,
)
from ..service import (
    allowed_mutations,
    consume_approval,
    create_investigation,
    owned,
    record_approval,
    require_budget,
    server_and_probe,
    start_baseline,
)

router = APIRouter(tags=["investigations"])


def _server_name(db: Session, inv: Investigation) -> str | None:
    rev = db.get(ServerRevision, inv.server_revision_id)
    return rev.config.get("name") if rev else None


def _get(db: Session, p: Principal, inv_id: uuid.UUID) -> Investigation:
    return owned(db, Investigation, inv_id, p.workspace_id, "investigation")


@router.post("/investigations", status_code=201)
def create(body: CreateInvestigationBody, request: Request, p: Principal = Depends(current_principal),
           db: Session = Depends(get_db), idempotency_key: str | None = Header(default=None)) -> Any:
    def run() -> tuple[int, dict[str, Any]]:
        probe = owned(db, Probe, body.probe_id, p.workspace_id, "probe")
        if not probe.read_only_confirmed:
            raise forbidden("This probe requires permission that has not been granted.", "probe_not_confirmed")
        rev = db.get(ServerRevision, probe.server_revision_id)
        server = db.get(Server, rev.server_id) if rev else None
        origin = server.origin if server else "imported"
        inv = create_investigation(db, p.workspace_id, probe, body.budget,
                                   "curated" if origin == "curated" else "local",
                                   server.scenario_id if server else None,
                                   "controlled" if origin == "curated" else "observed")
        audit(db, workspace_id=p.workspace_id, actor=p.actor, action="investigation.create",
              resource_type="investigation", resource_id=inv.id)
        db.commit()
        return 201, envelope(investigation_out(inv, _server_name(db, inv)))

    return idempotent(db, p, request, idempotency_key, body.model_dump(mode="json"), run)


@router.get("/investigations")
def list_investigations(p: Principal = Depends(current_principal), db: Session = Depends(get_db),
                        state: str | None = None, outcome: str | None = None,
                        q: str | None = Query(default=None, max_length=100), limit: int = Query(default=25, le=100),
                        cursor: str | None = None) -> dict[str, Any]:
    stmt = select(Investigation).where(Investigation.workspace_id == p.workspace_id)
    if state == "active":
        stmt = stmt.where(Investigation.state.in_(ACTIVE))
    elif state:
        stmt = stmt.where(Investigation.state == state)
    if outcome:
        stmt = stmt.where(Investigation.outcome == outcome)
    if q:
        stmt = stmt.where(Investigation.summary.ilike(f"%{q}%") | Investigation.scenario_id.ilike(f"%{q}%"))
    if cursor:
        stmt = stmt.where(Investigation.created_at < cursor)
    rows = db.scalars(stmt.order_by(Investigation.created_at.desc()).limit(limit + 1)).all()
    out = [investigation_out(i, _server_name(db, i)) for i in rows[:limit]]
    counts = dict(db.execute(select(Investigation.state, func.count()).where(
        Investigation.workspace_id == p.workspace_id).group_by(Investigation.state)).all())
    return envelope(out, next_cursor=rows[limit - 1].created_at.isoformat() if len(rows) > limit else None,
                    state_counts=counts)


@router.get("/investigations/compare")
def compare_runs(a: uuid.UUID, b: uuid.UUID, p: Principal = Depends(current_principal),
                 db: Session = Depends(get_db)) -> dict[str, Any]:
    left, right = _get(db, p, a), _get(db, p, b)
    for inv in (left, right):
        if inv.state not in TERMINAL:
            raise conflict("Both investigations must be completed before they can be compared.")
    notes = []
    if left.context_snapshot.get("probe_hash") != right.context_snapshot.get("probe_hash"):
        notes.append("The probes differ. Results are not directly comparable.")
    if left.context_snapshot.get("config_hash") != right.context_snapshot.get("config_hash"):
        notes.append("The server configurations differ.")

    def versions(inv: Investigation) -> dict[str, Any]:
        t = db.scalar(select(Trial).where(Trial.investigation_id == inv.id, Trial.side == "kiro").limit(1))
        return t.result.get("versions", {}) if t else {}

    lv, rv = versions(left), versions(right)
    if lv != rv:
        notes.append(f"Versions differ: {lv} vs {rv}")
    fields = ("outcome", "failure_signature", "first_divergence", "baseline_stable", "summary")
    diff = {f: {"a": getattr(left, f), "b": getattr(right, f), "same": getattr(left, f) == getattr(right, f)}
            for f in fields}
    return envelope({"a": investigation_out(left, _server_name(db, left)),
                     "b": investigation_out(right, _server_name(db, right)), "fields": diff,
                     "versions": {"a": lv, "b": rv}, "comparable": not notes[:2], "notes": notes})


@router.get("/investigations/{inv_id}")
def get_investigation(inv_id: uuid.UUID, p: Principal = Depends(current_principal),
                      db: Session = Depends(get_db)) -> dict[str, Any]:
    inv = _get(db, p, inv_id)
    server, probe, rev = server_and_probe(db, inv)
    approvals = db.scalars(select(Approval).where(Approval.investigation_id == inv.id)
                           .order_by(Approval.created_at)).all()
    repairs = db.scalars(select(Repair).where(Repair.investigation_id == inv.id).order_by(Repair.created_at)).all()
    pair_rows = db.scalars(select(Trial).where(Trial.investigation_id == inv.id)
                           .order_by(Trial.created_at)).all()
    return envelope({
        **investigation_out(inv, server.name),
        "server": {"config": rev.config, "config_hash": rev.config_hash, "revision": rev.revision,
                   "server_id": str(rev.server_id)},
        "probe": probe.model_dump(),
        "approvals": [{"id": str(a.id), "type": a.type, "decision": a.decision, "scope_hash": a.scope_hash,
                       "actor": a.actor, "consumed": a.consumed_at is not None,
                       "expires_at": a.expires_at.isoformat(), "repair_id": str(a.repair_id) if a.repair_id else None}
                      for a in approvals],
        "repairs": [repair_out(r) for r in repairs],
        "trials": [{"id": str(t.id), "phase": t.phase, "pair_index": t.pair_index, "side": t.side, "code": t.code,
                    "reason": t.result.get("reason"), "stage": t.result.get("stage"),
                    "duration_ms": t.result.get("duration_ms"), "versions": t.result.get("versions"),
                    "protocol_version": t.result.get("protocol_version"),
                    "invocation_observed": t.result.get("invocation_observed"),
                    "notes": t.result.get("notes") or [],
                    "experiment_id": str(t.experiment_id) if t.experiment_id else None,
                    "repair_id": str(t.repair_id) if t.repair_id else None} for t in pair_rows],
        "allowed_mutations": allowed_mutations(db, inv) if inv.state == "baseline_complete" else [],
    })


@router.post("/investigations/{inv_id}/approvals", status_code=201)
def approve(inv_id: uuid.UUID, body: ApprovalBody, p: Principal = Depends(current_principal),
            db: Session = Depends(get_db)) -> dict[str, Any]:
    _get(db, p, inv_id)
    inv = lock(db, inv_id)
    if inv.version != body.expected_version:
        raise conflict("The investigation changed. Review the latest plan before approving.", "version_conflict")
    scope: dict[str, Any] = {}
    precondition = None
    expected_scope = inv.scope_hash
    if body.type == "experiments":
        if inv.state not in ("baseline_complete", "awaiting_repair_approval"):
            raise conflict("Experiments can be approved after a stable baseline.")
        max_pairs = body.max_pairs or int(inv.budget.get("max_pairs", 24))
        if max_pairs > int(inv.budget.get("max_pairs", 24)):
            raise forbidden("The requested experiment budget exceeds the investigation budget.", "budget_exceeds")
        scope = {"max_pairs": max_pairs, "mutations": [m["id"] for m in allowed_mutations(db, inv)]}
        expected_scope = content_hash({"investigation": str(inv.id), "type": "experiments", **scope,
                                       "scope_hash": inv.scope_hash})
    elif body.type in ("repair_test", "repair_apply"):
        if body.repair_id is None:
            raise ApiError(422, "repair_required", "Repair required", "Choose a repair to approve.")
        repair = owned(db, Repair, body.repair_id, p.workspace_id, "repair")
        precondition = repair.original_hash
        scope = {"repair_id": str(repair.id), "candidate_hash": repair.candidate_hash}
        if body.type == "repair_apply":
            if repair.status != "verified":
                raise forbidden("Only a verified repair can be applied locally.", "repair_not_verified")
            if not body.file_path or not body.file_hash:
                raise ApiError(422, "file_required", "File required", "Provide the file path and its current hash.")
            scope |= {"file_path": body.file_path, "file_hash": body.file_hash}
        expected_scope = content_hash({"type": body.type, **scope, "precondition": precondition})
    elif inv.state != "awaiting_approval":
        raise conflict(f"This investigation is {inv.state}; it no longer needs a baseline approval.")
    if body.scope_hash != expected_scope:
        raise forbidden("The approved scope does not match the current plan. Reload and review it again.",
                        "approval_scope_mismatch")
    approval = record_approval(db, inv, p.actor, body.type, expected_scope, body.decision, scope, precondition,
                               body.repair_id)
    if body.decision == "rejected":
        if body.type == "baseline":
            transition(db, inv, "completed", reason="baseline approval rejected")
            inv.outcome = "cancelled"
        elif body.type == "repair_test" and body.repair_id:
            repair = db.get(Repair, body.repair_id)
            if repair:
                repair.status = "rejected"
            emit(db, inv, "run.state", {"message": "Repair rejected. Your original configuration is unchanged."})
    db.commit()
    return envelope({"id": str(approval.id), "type": approval.type, "decision": approval.decision,
                     "scope_hash": approval.scope_hash, "expires_at": approval.expires_at.isoformat(),
                     "investigation": investigation_out(inv)})


@router.get("/investigations/{inv_id}/scopes")
def scopes(inv_id: uuid.UUID, repair_id: uuid.UUID | None = None, file_path: str | None = None,
           file_hash: str | None = None, p: Principal = Depends(current_principal),
           db: Session = Depends(get_db)) -> dict[str, Any]:
    """Exact scope hashes the UI shows and the operator approves."""
    inv = _get(db, p, inv_id)
    out: dict[str, Any] = {"baseline": inv.scope_hash, "version": inv.version}
    if inv.state in ("baseline_complete", "awaiting_repair_approval"):
        muts = allowed_mutations(db, inv)
        max_pairs = int(inv.budget.get("max_pairs", 24))
        scope = {"max_pairs": max_pairs, "mutations": [m["id"] for m in muts]}
        out["experiments"] = content_hash({"investigation": str(inv.id), "type": "experiments", **scope,
                                           "scope_hash": inv.scope_hash})
        out["experiments_scope"] = scope
    if repair_id:
        repair = owned(db, Repair, repair_id, p.workspace_id, "repair")
        base = {"repair_id": str(repair.id), "candidate_hash": repair.candidate_hash}
        out["repair_test"] = content_hash({"type": "repair_test", **base, "precondition": repair.original_hash})
        if file_path and file_hash:
            out["repair_apply"] = content_hash({"type": "repair_apply", **base, "file_path": file_path,
                                                "file_hash": file_hash, "precondition": repair.original_hash})
    return envelope(out)


@router.post("/investigations/{inv_id}/start", status_code=202)
def start(inv_id: uuid.UUID, body: StartBody, p: Principal = Depends(current_principal),
          db: Session = Depends(get_db)) -> dict[str, Any]:
    _get(db, p, inv_id)
    inv = lock(db, inv_id)
    if inv.state != "awaiting_approval":
        raise conflict(f"This investigation is {inv.state}.")
    consume_approval(db, inv, body.approval_id, "baseline", inv.scope_hash)
    job = start_baseline(db, inv, p.actor)
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="investigation.start",
          resource_type="investigation", resource_id=inv.id)
    db.commit()
    return envelope({"state": inv.state, "job_id": str(job.id), "message": "Investigation queued."},
                    status_url=f"/api/v1/investigations/{inv.id}")


@router.post("/investigations/{inv_id}/cancel", status_code=202)
def cancel(inv_id: uuid.UUID, p: Principal = Depends(current_principal),
           db: Session = Depends(get_db)) -> dict[str, Any]:
    _get(db, p, inv_id)
    inv = lock(db, inv_id)
    if inv.state in TERMINAL:
        raise conflict(f"This investigation is already {inv.state}.")
    leased = cancel_jobs(db, inv.id)
    from ..models import Job

    still_running = db.scalar(select(func.count()).select_from(Job).where(Job.investigation_id == inv.id,
                                                                         Job.status == "leased")) or 0
    if still_running:
        transition(db, inv, "cancel_requested", reason=f"cancel requested by {p.actor}")
    else:
        if "cancelled" in _allowed(inv):
            transition(db, inv, "cancelled", reason=f"cancelled by {p.actor}")
        else:
            transition(db, inv, "completed", reason=f"stopped by {p.actor}")
        inv.outcome = inv.outcome or "cancelled"
        emit(db, inv, "run.finished", {"outcome": inv.outcome})
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="investigation.cancel",
          resource_type="investigation", resource_id=inv.id, meta={"queued_cancelled": leased})
    db.commit()
    return envelope({"state": inv.state})


def _allowed(inv: Investigation) -> set[str]:
    from ..core import TRANSITIONS

    return TRANSITIONS.get(inv.state, set())


@router.post("/investigations/{inv_id}/retry", status_code=201)
def retry(inv_id: uuid.UUID, p: Principal = Depends(current_principal),
          db: Session = Depends(get_db)) -> dict[str, Any]:
    old = _get(db, p, inv_id)
    if old.state not in TERMINAL:
        raise conflict("Only finished investigations can be retried. Retrying creates a new run.")
    probe = db.get(Probe, old.probe_id)
    assert probe is not None
    inv = create_investigation(db, p.workspace_id, probe, old.budget, old.origin, old.scenario_id,
                               old.scenario_label, parent_id=old.id)
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="investigation.retry",
          resource_type="investigation", resource_id=inv.id, meta={"parent": str(old.id)})
    db.commit()
    return envelope(investigation_out(inv, _server_name(db, inv)))


@router.delete("/investigations/{inv_id}")
def delete_investigation(inv_id: uuid.UUID, p: Principal = Depends(current_principal),
                         db: Session = Depends(get_db)) -> dict[str, Any]:
    inv = _get(db, p, inv_id)
    if inv.state in ACTIVE:
        raise conflict("Cancel this investigation before deleting it.")
    db.delete(inv)
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="investigation.delete",
          resource_type="investigation", resource_id=inv_id)
    db.commit()
    return envelope({"deleted": True})


def _experiment_candidate(db: Session, inv: Investigation, mutation_ids: list[str],
                          set_values: dict[str, int]) -> tuple[ServerConfig, str]:
    server, _probe, rev = server_and_probe(db, inv)
    allowed = {m["id"]: m for m in allowed_mutations(db, inv)}
    unknown = [m for m in mutation_ids if m not in allowed]
    if unknown:
        raise ApiError(422, "mutation_not_allowed", "Experiment rejected",
                       f"Mutations outside the allowlist: {', '.join(unknown)}")
    atoms = extract_atoms(server, rev.optional_arg_groups)
    removals = {m for m in mutation_ids if not m.startswith(("set:", "remove:"))}
    edits: list[RepairEdit] = []
    labels = []
    for mid in mutation_ids:
        if mid == "set:timeout":
            value = set_values.get("timeout")
            if value is None or not 1000 <= value <= 120000:
                raise ApiError(422, "invalid_value", "Experiment rejected", "timeout must be 1000 to 120000 ms")
            edits.append(RepairEdit(op="set", field="timeout", value=value))
            labels.append(f"timeout = {value} ms")
        elif mid == "remove:cwd":
            edits.append(RepairEdit(op="remove", field="cwd"))
            labels.append("remove cwd")
        else:
            labels.append(allowed[mid]["label"])
    from wiretrace_runner.reduce import apply_removal

    candidate = apply_removal(server, atoms, {a.id for a in atoms} - removals)
    if edits:
        candidate = apply_edits(candidate, edits)
    return candidate, "; ".join(labels)


@router.post("/investigations/{inv_id}/experiments", status_code=202)
def propose_experiment(inv_id: uuid.UUID, body: ExperimentBody, p: Principal = Depends(current_principal),
                       db: Session = Depends(get_db)) -> dict[str, Any]:
    _get(db, p, inv_id)
    inv = lock(db, inv_id)
    return envelope(run_experiment(db, inv, body, p.actor, None))


def run_experiment(db: Session, inv: Investigation, body: ExperimentBody, actor: str,
                   worker_task_id: str | None) -> dict[str, Any]:
    if inv.state not in ("baseline_complete", "awaiting_repair_approval"):
        raise conflict(f"Experiments run after a stable baseline; this investigation is {inv.state}.")
    if not inv.failure_signature:
        raise conflict("There is no stable target failure to experiment on.")
    approval = db.get(Approval, body.approval_id)
    if approval is None or approval.investigation_id != inv.id or approval.type != "experiments" or \
            approval.decision != "approved" or approval.revoked_at is not None or approval.expires_at < now():
        raise forbidden("Experiments need an active operator approval.", "approval_missing")
    candidate, label = _experiment_candidate(db, inv, body.mutation_ids, body.set_values)
    repetitions = int(inv.budget.get("repetitions", 2))
    require_budget(db, inv, repetitions)
    seq = (db.scalar(select(func.count()).select_from(Experiment).where(Experiment.investigation_id == inv.id))
           or 0) + 1
    exp = Experiment(workspace_id=inv.workspace_id, investigation_id=inv.id, kind="controlled",
                     hypothesis=body.rationale, hypothesis_status="testing",
                     mutation={"mutation_ids": body.mutation_ids, "set_values": body.set_values}, label=label,
                     candidate_hash=candidate.fingerprint(), status="queued", proposed_by=actor,
                     worker_task_id=worker_task_id, evidence_ids=body.evidence_ids, seq=seq)
    db.add(exp)
    db.flush()
    _server, probe, _rev = server_and_probe(db, inv)
    probe = probe.model_copy(update={"timeout_ms": int(inv.budget.get("max_trial_seconds", 120)) * 1000})
    enqueue(db, workspace_id=inv.workspace_id, investigation_id=inv.id, kind="experiment",
            payload={"server": candidate.model_dump(mode="json"), "probe": probe.model_dump(mode="json"),
                     "target_signature": inv.failure_signature, "repetitions": repetitions,
                     "experiment_id": str(exp.id), "phase": "experiment"},
            dedupe_key=f"experiment:{exp.id}", target=inv.execution_plan.get("target", "local"))
    transition(db, inv, "investigating", reason=f"experiment proposed by {actor}")
    emit(db, inv, "experiment.started", {"experiment_id": str(exp.id), "label": label, "proposed_by": actor,
                                         "rationale": body.rationale[:500]})
    audit(db, workspace_id=inv.workspace_id, actor=actor, action="experiment.queue", resource_type="experiment",
          resource_id=exp.id, meta={"mutations": body.mutation_ids})
    db.commit()
    return experiment_out(exp)


@router.post("/investigations/{inv_id}/reduce", status_code=202)
def reduce(inv_id: uuid.UUID, body: ReduceBody, p: Principal = Depends(current_principal),
           db: Session = Depends(get_db)) -> dict[str, Any]:
    _get(db, p, inv_id)
    inv = lock(db, inv_id)
    if inv.state not in ("baseline_complete", "awaiting_repair_approval"):
        raise conflict(f"Reduction runs after a stable baseline; this investigation is {inv.state}.")
    if not inv.failure_signature:
        raise conflict("There is no stable target failure to reduce.")
    approval = db.get(Approval, body.approval_id)
    if approval is None or approval.investigation_id != inv.id or approval.type != "experiments" or \
            approval.decision != "approved" or approval.expires_at < now() or approval.revoked_at is not None:
        raise forbidden("Reduction needs an active experiments approval.", "approval_missing")
    server, probe, rev = server_and_probe(db, inv)
    atoms = extract_atoms(server, rev.optional_arg_groups)
    if not atoms:
        raise conflict("This configuration has no optional elements to remove.", "no_atoms")
    repetitions = int(inv.budget.get("repetitions", 2))
    remaining = require_budget(db, inv, repetitions)
    max_pairs = min(int(approval.scope.get("max_pairs", remaining)), remaining)
    budget_tests = max(1, (max_pairs - repetitions) // repetitions)
    probe = probe.model_copy(update={"timeout_ms": int(inv.budget.get("max_trial_seconds", 120)) * 1000})
    job = enqueue(db, workspace_id=inv.workspace_id, investigation_id=inv.id, kind="reduce",
                  payload={"server": server.model_dump(mode="json"), "probe": probe.model_dump(mode="json"),
                           "target_signature": inv.failure_signature, "repetitions": repetitions,
                           "optional_arg_groups": rev.optional_arg_groups, "budget_tests": budget_tests,
                           "phase": "reduction"},
                  dedupe_key=f"reduce:{inv.id}:{approval.id}", target=inv.execution_plan.get("target", "local"))
    transition(db, inv, "reducing", reason=f"reduction approved by {p.actor}")
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="reduction.start", resource_type="investigation",
          resource_id=inv.id, meta={"budget_tests": budget_tests})
    db.commit()
    return envelope({"job_id": str(job.id), "state": inv.state, "budget_tests": budget_tests})


@router.get("/investigations/{inv_id}/trials")
def trials(inv_id: uuid.UUID, p: Principal = Depends(current_principal), db: Session = Depends(get_db),
           side: str | None = None, phase: str | None = None) -> dict[str, Any]:
    inv = _get(db, p, inv_id)
    stmt = select(Trial).where(Trial.investigation_id == inv.id)
    if side:
        stmt = stmt.where(Trial.side == side)
    if phase:
        stmt = stmt.where(Trial.phase == phase)
    return envelope([trial_out(t) for t in db.scalars(stmt.order_by(Trial.created_at)).all()])


@router.get("/investigations/{inv_id}/traces")
def traces(inv_id: uuid.UUID, p: Principal = Depends(current_principal), db: Session = Depends(get_db),
           trial_id: uuid.UUID | None = None, q: str | None = Query(default=None, max_length=100),
           limit: int = Query(default=500, le=2000)) -> dict[str, Any]:
    inv = _get(db, p, inv_id)
    trial_ids = select(Trial.id).where(Trial.investigation_id == inv.id)
    stmt = select(TraceEventRow).where(TraceEventRow.trial_id.in_(trial_ids))
    if trial_id:
        stmt = stmt.where(TraceEventRow.trial_id == trial_id)
    if q:
        stmt = stmt.where(TraceEventRow.summary.ilike(f"%{q}%") | TraceEventRow.method.ilike(f"%{q}%"))
    rows = db.scalars(stmt.order_by(TraceEventRow.trial_id, TraceEventRow.seq).limit(limit)).all()
    return envelope([trace_out(e) for e in rows])


@router.get("/investigations/{inv_id}/experiments")
def experiments(inv_id: uuid.UUID, p: Principal = Depends(current_principal),
                db: Session = Depends(get_db)) -> dict[str, Any]:
    inv = _get(db, p, inv_id)
    rows = db.scalars(select(Experiment).where(Experiment.investigation_id == inv.id)
                      .order_by(Experiment.seq, Experiment.created_at)).all()
    return envelope([experiment_out(x) for x in rows])


@router.get("/investigations/{inv_id}/events")
async def events(inv_id: uuid.UUID, request: Request, p: Principal = Depends(current_principal),
                 last_event_id: str | None = Header(default=None), after: int | None = None) -> EventSourceResponse:
    """Replayable SSE. Resumes from Last-Event-ID; authorization is checked on subscribe."""
    workspace_id = p.workspace_id
    with session_factory()() as db:
        inv = db.get(Investigation, inv_id)
        if inv is None or inv.workspace_id != workspace_id:
            raise not_found("investigation")
    cursor = int(last_event_id) if last_event_id and last_event_id.isdigit() else (after or 0)

    async def stream() -> AsyncIterator[dict[str, Any]]:
        nonlocal cursor
        idle = 0
        while True:
            if await request.is_disconnected():
                return
            with session_factory()() as db:
                rows = db.scalars(select(RunEvent).where(RunEvent.investigation_id == inv_id,
                                                         RunEvent.seq > cursor).order_by(RunEvent.seq).limit(200)).all()
                state = db.scalar(select(Investigation.state).where(Investigation.id == inv_id))
            for row in rows:
                cursor = row.seq
                yield {"id": str(row.seq), "event": row.type,
                       "data": json.dumps({**row.payload, "seq": row.seq, "state_version": row.state_version,
                                           "at": row.created_at.isoformat()})}
            if not rows and state in TERMINAL:
                return
            idle = 0 if rows else idle + 1
            if idle and idle % 30 == 0:
                yield {"event": "heartbeat", "data": "{}"}
            await asyncio.sleep(0.5)

    return EventSourceResponse(stream(), ping=15)
