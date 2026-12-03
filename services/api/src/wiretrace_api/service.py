"""Investigation workflows shared by browser routes, runner routes and Crew tools."""

from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from wiretrace_runner.canonical import content_hash
from wiretrace_runner.contracts import ProbeSpec, ServerConfig
from wiretrace_runner.reduce import extract_atoms
from wiretrace_runner.repair import RepairProposal, UnsafeRepair, apply_edits, unified_diff

from .core import audit, emit, enqueue, lock, now, transition
from .errors import ApiError, conflict, forbidden, not_found
from .models import (
    Approval,
    Experiment,
    Investigation,
    Job,
    Monitor,
    MonitorRun,
    Probe,
    Repair,
    ServerRevision,
    TraceEventRow,
    Trial,
)
from .settings import get_settings

APPROVAL_TTL = timedelta(hours=2)


def owned(db: Session, model: Any, obj_id: uuid.UUID, workspace_id: uuid.UUID, what: str) -> Any:
    obj = db.get(model, obj_id)
    if obj is None or obj.workspace_id != workspace_id:
        raise not_found(what)
    return obj


def server_and_probe(db: Session, inv: Investigation) -> tuple[ServerConfig, ProbeSpec, ServerRevision]:
    rev = db.get(ServerRevision, inv.server_revision_id)
    probe = db.get(Probe, inv.probe_id)
    assert rev is not None and probe is not None
    return ServerConfig.model_validate(rev.config), ProbeSpec.model_validate(probe.spec), rev


def default_budget(origin: str) -> dict[str, Any]:
    settings = get_settings()
    if origin == "curated" and settings.hosted:
        return {"max_pairs": 8, "max_trial_seconds": 120, "max_wall_minutes": 10, "repetitions": 2}
    return {"max_pairs": settings.wiretrace_max_pairs, "max_trial_seconds": settings.wiretrace_max_trial_seconds,
            "max_wall_minutes": 30, "repetitions": 2}


def execution_plan(server: ServerConfig, probe: ProbeSpec, rev: ServerRevision, budget: dict[str, Any],
                   origin: str) -> dict[str, Any]:
    plan = {
        "transport": server.transport,
        "command": server.command,
        "args": server.args,
        "env_keys": sorted(server.env),
        "secret_refs": server.secret_refs(),
        "cwd": server.cwd,
        "timeout": server.timeout,
        "tool": probe.tool,
        "arguments": probe.arguments,
        "protocol_mode": probe.protocol_mode,
        "allow_skills": probe.allow_skills,
        "effects": probe.allowed_effects,
        "config_hash": rev.config_hash,
        "probe_hash": probe.fingerprint(),
        "budget": budget,
        "clients": ["reference: official MCP Python SDK", "kiro: installed Kiro CLI (V3 headless)"],
        "kiro_flags": ["--v3", "--no-interactive", "--output-format stream-json", "--require-mcp-startup",
                       f"--trust-tools=@{server.name}/{probe.tool}"],
        "isolation": "fresh temporary workspace per trial; dedicated agent file; includeMcpJson false",
        "origin": origin,
        "target": "hosted" if origin == "curated" and get_settings().hosted else "local",
    }
    plan["scope_hash"] = content_hash({k: v for k, v in plan.items() if k != "scope_hash"})
    return plan


def create_investigation(db: Session, workspace_id: uuid.UUID, probe_row: Probe, budget: dict[str, Any] | None,
                         origin: str, scenario_id: str | None, scenario_label: str,
                         parent_id: uuid.UUID | None = None) -> Investigation:
    rev = db.get(ServerRevision, probe_row.server_revision_id)
    assert rev is not None
    server = ServerConfig.model_validate(rev.config)
    probe = ProbeSpec.model_validate(probe_row.spec)
    merged = {**default_budget(origin), **(budget or {})}
    settings = get_settings()
    if merged["max_pairs"] > 60 or merged["max_trial_seconds"] > 300:
        raise ApiError(422, "budget_exceeds_limit", "Budget too large", "Budget exceeds the configured maximum.")
    if origin == "curated" and settings.hosted:
        merged["max_pairs"] = min(merged["max_pairs"], 8)
    else:
        merged["max_pairs"] = min(merged["max_pairs"], max(settings.wiretrace_max_pairs, 1) if parent_id is None
                                  else merged["max_pairs"])
    plan = execution_plan(server, probe, rev, merged, origin)
    inv = Investigation(workspace_id=workspace_id, probe_id=probe_row.id, server_revision_id=rev.id,
                        state="awaiting_approval", origin=origin, scenario_id=scenario_id,
                        scenario_label=scenario_label, budget=merged, usage={"pairs": 0},
                        scope_hash=plan["scope_hash"], execution_plan=plan, parent_id=parent_id,
                        context_snapshot={"config_hash": rev.config_hash, "probe_hash": probe_row.probe_hash})
    db.add(inv)
    db.flush()
    emit(db, inv, "approval.required", {"type": "baseline", "scope_hash": plan["scope_hash"]})
    return inv


def record_approval(db: Session, inv: Investigation, actor: str, type_: str, scope_hash: str, decision: str,
                    scope: dict[str, Any] | None = None, precondition_hash: str | None = None,
                    repair_id: uuid.UUID | None = None) -> Approval:
    approval = Approval(workspace_id=inv.workspace_id, investigation_id=inv.id, repair_id=repair_id, type=type_,
                        actor=actor, scope_hash=scope_hash, precondition_hash=precondition_hash, scope=scope or {},
                        decision=decision, expires_at=now() + APPROVAL_TTL)
    db.add(approval)
    db.flush()
    audit(db, workspace_id=inv.workspace_id, actor=actor, action=f"approval.{decision}", resource_type="approval",
          resource_id=approval.id, meta={"type": type_, "scope_hash": scope_hash})
    return approval


def consume_approval(db: Session, inv: Investigation, approval_id: uuid.UUID, type_: str, scope_hash: str) -> Approval:
    approval = db.scalar(select(Approval).where(Approval.id == approval_id).with_for_update())
    if approval is None or approval.investigation_id != inv.id or approval.workspace_id != inv.workspace_id:
        raise not_found("approval")
    if approval.type != type_ or approval.decision != "approved":
        raise forbidden("This action requires an approval that has not been granted.", "approval_missing")
    if approval.revoked_at is not None or approval.expires_at < now():
        raise forbidden("The approval expired or was revoked. Review and approve again.", "approval_expired")
    if approval.scope_hash != scope_hash:
        raise forbidden("The approved scope no longer matches. Review the changed plan and approve again.",
                        "approval_scope_mismatch")
    if approval.consumed_at is not None:
        raise conflict("This approval was already used.", "approval_used")
    approval.consumed_at = now()
    return approval


def pairs_used(db: Session, inv: Investigation) -> int:
    trials = db.scalar(select(func.count()).select_from(Trial).where(Trial.investigation_id == inv.id)) or 0
    return int(trials) // 2


def require_budget(db: Session, inv: Investigation, pairs_needed: int) -> int:
    used = pairs_used(db, inv)
    remaining = int(inv.budget.get("max_pairs", 24)) - used
    if remaining < pairs_needed:
        raise ApiError(409, "budget_exhausted", "Budget exhausted",
                       f"{used} of {inv.budget.get('max_pairs')} paired trials used; {pairs_needed} more are needed.")
    return remaining


def start_baseline(db: Session, inv: Investigation, actor: str) -> Job:
    server, probe, _rev = server_and_probe(db, inv)
    repetitions = int(inv.budget.get("repetitions", 2))
    require_budget(db, inv, repetitions)
    transition(db, inv, "queued", reason=f"approved by {actor}")
    probe = probe.model_copy(update={"timeout_ms": int(inv.budget.get("max_trial_seconds", 120)) * 1000})
    job = enqueue(db, workspace_id=inv.workspace_id, investigation_id=inv.id, kind="baseline",
                  payload={"server": server.model_dump(mode="json"), "probe": probe.model_dump(mode="json"),
                           "repetitions": repetitions, "phase": "baseline"},
                  dedupe_key=f"baseline:{inv.id}", target=inv.execution_plan.get("target", "local"))
    emit(db, inv, "run.state", {"from": "queued", "to": "queued", "message": "Queued. Waiting for a runner.",
                                "version": inv.version})
    return job


def allowed_mutations(db: Session, inv: Investigation) -> list[dict[str, Any]]:
    server, _probe, rev = server_and_probe(db, inv)
    atoms = extract_atoms(server, rev.optional_arg_groups)
    out = [{"id": a.id, "kind": "remove", "label": f"Remove {a.label}", "atom": a.model_dump()} for a in atoms]
    if server.timeout is not None or server.transport == "stdio":
        out.append({"id": "set:timeout", "kind": "set", "field": "timeout",
                    "label": "Set connection timeout (ms, 1000 to 120000)", "range": [1000, 120000]})
    if server.cwd:
        out.append({"id": "remove:cwd", "kind": "remove", "field": "cwd",
                    "label": "Launch the reference client without cwd"})
    return out


def create_repair(db: Session, inv: Investigation, proposal: RepairProposal, proposed_by: str) -> Repair:
    server, _probe, rev = server_and_probe(db, inv)
    try:
        candidate = apply_edits(server, proposal.edits)
    except (UnsafeRepair, ValueError) as exc:
        raise ApiError(422, "unsafe_repair", "Repair rejected", str(exc)) from exc
    if candidate.fingerprint() == server.fingerprint():
        raise ApiError(422, "empty_repair", "Repair rejected", "The proposed edits do not change the configuration.")
    existing = db.scalar(select(Repair).where(Repair.investigation_id == inv.id,
                                              Repair.candidate_hash == candidate.fingerprint()))
    if existing is not None:
        return existing
    repair = Repair(workspace_id=inv.workspace_id, investigation_id=inv.id, original_hash=rev.config_hash,
                    proposal=proposal.model_dump(mode="json"), candidate_config=candidate.model_dump(mode="json"),
                    candidate_hash=candidate.fingerprint(), diff=unified_diff(server, candidate),
                    proposed_by=proposed_by)
    db.add(repair)
    db.flush()
    emit(db, inv, "repair.proposed", {"repair_id": str(repair.id), "proposed_by": proposed_by,
                                      "rationale": proposal.rationale[:500]})
    return repair


# Runner job completion ------------------------------------------------------------------------------------


def store_trial(db: Session, job: Job, body: dict[str, Any]) -> Trial:
    inv = lock(db, job.investigation_id) if job.investigation_id else None
    if inv is None:
        raise ApiError(400, "no_investigation", "Bad request", "This job has no investigation.")
    trial_data = body["trial"]
    result = trial_data["result"]
    trial = Trial(workspace_id=job.workspace_id, investigation_id=inv.id,
                  experiment_id=uuid.UUID(body["experiment_id"]) if body.get("experiment_id") else None,
                  repair_id=uuid.UUID(body["repair_id"]) if body.get("repair_id") else None,
                  phase=body.get("phase", job.kind), pair_index=int(body.get("pair_index", 0)), side=result["side"],
                  config_hash=trial_data["config_hash"], probe_hash=trial_data["probe_hash"], result=result,
                  code=result["code"], details=body.get("details", {}), redaction=body.get("redaction", {}),
                  started_at=trial_data["started_at"], finished_at=trial_data["finished_at"])
    db.add(trial)
    db.flush()
    for ev in trial_data["events"][:5000]:
        db.add(TraceEventRow(workspace_id=job.workspace_id, trial_id=trial.id, seq=ev["seq"], side=ev["side"],
                             source=ev["source"], stage=ev["stage"], direction=ev["direction"], method=ev.get("method"),
                             jsonrpc_id=ev.get("jsonrpc_id"), status=ev["status"], mono_ns=ev["mono_ns"],
                             utc=ev["utc"], bytes=ev.get("bytes", 0), truncated=ev.get("truncated", False),
                             observed=ev.get("observed", True), summary=ev.get("summary", ""),
                             payload=ev.get("payload")))
    inv.usage = {**inv.usage, "pairs": pairs_used(db, inv)}
    emit(db, inv, "trial.finished", {"trial_id": str(trial.id), "side": result["side"], "code": result["code"],
                                     "reason": result["reason"], "phase": trial.phase, "pair_index": trial.pair_index,
                                     "events": len(trial_data["events"])})
    return trial


def complete_job(db: Session, job: Job, status: str, result: dict[str, Any] | None, error: str | None) -> None:
    job.status = status
    job.result = result
    job.error = error
    job.finished_at = now()
    if job.investigation_id is None:
        return
    inv = lock(db, job.investigation_id)
    if inv.state == "cancel_requested":
        transition(db, inv, "cancelled", reason="cancelled by operator")
        inv.outcome = inv.outcome or "cancelled"
        emit(db, inv, "run.finished", {"outcome": inv.outcome})
        _finish_monitor_run(db, job, inv)
        return
    if status != "done" or result is None:
        emit(db, inv, "run.error", {"message": error or "the runner reported a failure", "job_id": str(job.id)})
        if "failed" in _next(inv):
            transition(db, inv, "failed", reason=error or "runner failure")
        _finish_monitor_run(db, job, inv)
        return
    handler = {"baseline": _done_baseline, "experiment": _done_experiment, "reduce": _done_reduce,
               "verify_repair": _done_verify, "apply_repair": _done_apply, "rollback_repair": _done_apply}[job.kind]
    handler(db, job, inv, result)


def _next(inv: Investigation) -> set[str]:
    from .core import TRANSITIONS

    return TRANSITIONS.get(inv.state, set())


def _done_baseline(db: Session, job: Job, inv: Investigation, result: dict[str, Any]) -> None:
    if inv.state == "queued":
        transition(db, inv, "baseline_running")
    transition(db, inv, "comparing")
    inv.baseline_stable = bool(result["stable"])
    inv.first_divergence = result.get("first_divergence")
    inv.failure_signature = result.get("target_signature")
    inv.summary = result["summary"]
    if inv.first_divergence:
        emit(db, inv, "divergence.detected", {"stage": inv.first_divergence["stage"],
                                              "explanation": inv.first_divergence.get("explanation")})
    outcome = result["outcome"]
    inv.outcome = outcome
    if outcome == "failure_reproduced" and inv.baseline_stable:
        transition(db, inv, "baseline_complete", reason="stable target failure")
        for proposal in result.get("repair_proposals", []):
            create_repair(db, inv, RepairProposal.model_validate(proposal), "engine_rule")
        emit(db, inv, "approval.required", {"type": "experiments",
                                            "message": "Approve bounded experiments to isolate the failure."})
    else:
        transition(db, inv, "completed", reason=f"baseline outcome {outcome}")
        emit(db, inv, "run.finished", {"outcome": outcome, "summary": inv.summary})
    _finish_monitor_run(db, job, inv)


def _done_experiment(db: Session, job: Job, inv: Investigation, result: dict[str, Any]) -> None:
    exp = db.get(Experiment, uuid.UUID(job.payload["experiment_id"]))
    if exp is not None:
        exp.outcome = result["outcome"]
        exp.reason = result["reason"]
        exp.status = "done"
        exp.finished_at = now()
        exp.hypothesis_status = {"TARGET_FAIL": "contradicted", "PASS": "supported"}.get(result["outcome"],
                                                                                          "inconclusive")
        emit(db, inv, "experiment.finished", {"experiment_id": str(exp.id), "outcome": exp.outcome,
                                              "hypothesis_status": exp.hypothesis_status, "label": exp.label})
    if inv.state == "investigating":
        transition(db, inv, "baseline_complete", reason="experiment finished")


def _done_reduce(db: Session, job: Job, inv: Investigation, result: dict[str, Any]) -> None:
    inv.reduction = result["reduction"]
    inv.reduced_config = result.get("final_config")
    seq_base = db.scalar(select(func.count()).select_from(Experiment).where(Experiment.investigation_id == inv.id)) or 0
    for i, step in enumerate(result["reduction"].get("steps", []), 1):
        db.add(Experiment(workspace_id=inv.workspace_id, investigation_id=inv.id, kind="reduction",
                          hypothesis=f"Keeping only {', '.join(step['candidate_atoms']) or 'no optional atoms'} "
                                     "still reproduces the target failure",
                          mutation={"keep": step["candidate_atoms"]}, label=f"{step['phase']}: keep "
                          f"{len(step['candidate_atoms'])} atoms", candidate_hash=step["candidate_hash"],
                          outcome=step["outcome"], cached=step["cached"], status="done", proposed_by="engine",
                          seq=seq_base + i, finished_at=now()))
    confirm = result.get("confirmation")
    emit(db, inv, "reduction.progress", {"status": result["reduction"]["status"],
                                         "removed": result["reduction"]["removed_count"],
                                         "original": result["reduction"]["original_count"],
                                         "confirmation": confirm})
    transition(db, inv, "baseline_complete", reason="reduction finished")
    if db.scalar(select(func.count()).select_from(Repair).where(Repair.investigation_id == inv.id)):
        transition(db, inv, "awaiting_repair_approval", reason="repair proposals available")


def _done_verify(db: Session, job: Job, inv: Investigation, result: dict[str, Any]) -> None:
    repair = db.get(Repair, uuid.UUID(job.payload["repair_id"]))
    assert repair is not None
    repair.verification = result
    repair.status = "verified" if result["verified"] else "unverified"
    emit(db, inv, "repair.verified", {"repair_id": str(repair.id), "verified": result["verified"],
                                      "summary": result["summary"]})
    if result["verified"]:
        inv.outcome = "repair_verified"
        inv.summary = result["summary"]
        transition(db, inv, "completed", reason="repair verified")
        emit(db, inv, "run.finished", {"outcome": inv.outcome, "summary": inv.summary})
    else:
        transition(db, inv, "awaiting_repair_approval", reason="repair not verified")


def _done_apply(db: Session, job: Job, inv: Investigation, result: dict[str, Any]) -> None:
    repair = db.get(Repair, uuid.UUID(job.payload["repair_id"]))
    assert repair is not None
    repair.apply_status = result["apply_status"]
    repair.apply_details = result
    audit(db, workspace_id=inv.workspace_id, actor="runner", action=f"repair.{job.kind}", resource_type="repair",
          resource_id=repair.id, outcome="ok" if result.get("ok") else "failed", reason=result.get("message", ""))
    emit(db, inv, "repair.verified" if job.kind == "apply_repair" else "run.state",
         {"repair_id": str(repair.id), "apply_status": repair.apply_status, "message": result.get("message")})


def _finish_monitor_run(db: Session, job: Job, inv: Investigation) -> None:
    run_id = job.payload.get("monitor_run_id")
    if not run_id:
        return
    run = db.get(MonitorRun, uuid.UUID(run_id))
    monitor = db.get(Monitor, run.monitor_id) if run else None
    if run is None or monitor is None:
        return
    expected = monitor.expected
    run.status = "done"
    run.finished_at = now()
    if inv.outcome in (None, "inconclusive", "cancelled") or inv.state in ("failed", "interrupted"):
        run.regression = "unresolved"
    elif inv.outcome == expected.get("outcome") and inv.failure_signature == expected.get("signature"):
        run.regression = "unchanged"
    elif inv.outcome == "both_passed":
        run.regression = "improved"
    else:
        run.regression = "regressed"
    run.detail = {"outcome": inv.outcome, "expected_outcome": expected.get("outcome"),
                  "signature_matches": inv.failure_signature == expected.get("signature")}
    monitor.last_outcome = run.regression
    monitor.last_run_at = now()
    emit(db, inv, "monitor.result", {"monitor_id": str(monitor.id), "regression": run.regression})
