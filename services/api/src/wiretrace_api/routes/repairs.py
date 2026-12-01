from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from wiretrace_runner.contracts import ServerConfig
from wiretrace_runner.repair import RepairProposal

from ..auth import Principal, current_principal
from ..core import audit, emit, enqueue, lock, transition
from ..db import get_db
from ..errors import ApiError, conflict, envelope, forbidden
from ..models import Investigation, Repair
from ..schemas import RepairActionBody, RepairBody, repair_out
from ..service import consume_approval, create_repair, owned, require_budget, server_and_probe
from ..settings import get_settings

router = APIRouter(tags=["repairs"])


def propose(db: Session, inv: Investigation, body: RepairBody, actor: str) -> Repair:
    if inv.state not in ("baseline_complete", "awaiting_repair_approval", "investigating", "reducing"):
        raise conflict(f"Repairs are proposed after a stable baseline; this investigation is {inv.state}.")
    if not inv.failure_signature:
        raise conflict("No repair supported by the evidence yet.")
    proposal = RepairProposal(edits=body.edits, rationale=body.rationale, evidence_for=body.evidence_ids,
                              source="crew_worker" if actor.startswith("crew") else "operator")
    repair = create_repair(db, inv, proposal, actor)
    if inv.state == "baseline_complete":
        transition(db, inv, "awaiting_repair_approval", reason="repair proposed")
    audit(db, workspace_id=inv.workspace_id, actor=actor, action="repair.propose", resource_type="repair",
          resource_id=repair.id)
    return repair


@router.post("/investigations/{inv_id}/repairs", status_code=201)
def propose_repair(inv_id: uuid.UUID, body: RepairBody, p: Principal = Depends(current_principal),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    owned(db, Investigation, inv_id, p.workspace_id, "investigation")
    inv = lock(db, inv_id)
    repair = propose(db, inv, body, p.actor)
    db.commit()
    return envelope(repair_out(repair))


@router.get("/repairs/{repair_id}")
def get_repair(repair_id: uuid.UUID, p: Principal = Depends(current_principal),
               db: Session = Depends(get_db)) -> dict[str, Any]:
    return envelope(repair_out(owned(db, Repair, repair_id, p.workspace_id, "repair")))


@router.post("/repairs/{repair_id}/verify", status_code=202)
def verify(repair_id: uuid.UUID, body: RepairActionBody, p: Principal = Depends(current_principal),
           db: Session = Depends(get_db)) -> dict[str, Any]:
    repair = owned(db, Repair, repair_id, p.workspace_id, "repair")
    inv = lock(db, repair.investigation_id)
    if body.approval_id is None:
        raise forbidden("Testing a repair requires an approval.", "approval_missing")
    if repair.status in ("verified", "rejected"):
        raise conflict(f"This repair is already {repair.status}.")
    if inv.state == "baseline_complete":
        transition(db, inv, "awaiting_repair_approval", reason="repair test requested")
    if inv.state != "awaiting_repair_approval":
        raise conflict(f"This investigation is {inv.state}.")
    from wiretrace_runner.canonical import content_hash

    scope = content_hash({"type": "repair_test", "repair_id": str(repair.id), "candidate_hash": repair.candidate_hash,
                          "precondition": repair.original_hash})
    consume_approval(db, inv, body.approval_id, "repair_test", scope)
    server, probe, rev = server_and_probe(db, inv)
    if rev.config_hash != repair.original_hash:
        raise conflict("The server configuration changed since this repair was proposed.", "precondition_failed")
    repetitions = int(inv.budget.get("repetitions", 2))
    require_budget(db, inv, repetitions * 2)
    probe = probe.model_copy(update={"timeout_ms": int(inv.budget.get("max_trial_seconds", 120)) * 1000})
    repair.status = "verifying"
    enqueue(db, workspace_id=inv.workspace_id, investigation_id=inv.id, kind="verify_repair",
            payload={"original": server.model_dump(mode="json"),
                     "repaired": ServerConfig.model_validate(repair.candidate_config).model_dump(mode="json"),
                     "probe": probe.model_dump(mode="json"), "target_signature": inv.failure_signature,
                     "repetitions": repetitions, "repair_id": str(repair.id), "phase": "repair"},
            dedupe_key=f"verify:{repair.id}:{body.approval_id}", target=inv.execution_plan.get("target", "local"))
    transition(db, inv, "verifying_repair", reason=f"repair test approved by {p.actor}")
    emit(db, inv, "run.state", {"message": "Repeating the original and repaired probes..."})
    db.commit()
    return envelope(repair_out(repair))


@router.post("/repairs/{repair_id}/reject")
def reject(repair_id: uuid.UUID, body: RepairActionBody, p: Principal = Depends(current_principal),
           db: Session = Depends(get_db)) -> dict[str, Any]:
    repair = owned(db, Repair, repair_id, p.workspace_id, "repair")
    inv = lock(db, repair.investigation_id)
    if repair.status in ("verifying",):
        raise conflict("This repair is being verified.")
    repair.status = "rejected"
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="repair.reject", resource_type="repair",
          resource_id=repair.id, reason=body.reason)
    emit(db, inv, "run.state", {"message": "Repair rejected. Your original configuration is unchanged."})
    db.commit()
    return envelope(repair_out(repair))


def _local_only(p: Principal) -> None:
    if get_settings().hosted:
        raise ApiError(403, "local_only", "Forbidden",
                       "Hosted repairs run only in a disposable sandbox. Applying to files is local only.")


@router.post("/repairs/{repair_id}/apply", status_code=202)
def apply(repair_id: uuid.UUID, body: RepairActionBody, p: Principal = Depends(current_principal),
          db: Session = Depends(get_db)) -> dict[str, Any]:
    _local_only(p)
    repair = owned(db, Repair, repair_id, p.workspace_id, "repair")
    inv = lock(db, repair.investigation_id)
    if repair.status != "verified":
        raise forbidden("Only a verified repair can be applied.", "repair_not_verified")
    if body.approval_id is None:
        raise forbidden("Applying a repair requires a separate approval.", "approval_missing")
    from ..models import Approval

    approval = db.get(Approval, body.approval_id)
    if approval is None or approval.type != "repair_apply" or approval.repair_id != repair.id:
        raise forbidden("Applying a repair requires a separate approval.", "approval_missing")
    from wiretrace_runner.canonical import content_hash

    scope = content_hash({"type": "repair_apply", "repair_id": str(repair.id),
                          "candidate_hash": repair.candidate_hash, "file_path": approval.scope.get("file_path"),
                          "file_hash": approval.scope.get("file_hash"), "precondition": repair.original_hash})
    consume_approval(db, inv, approval.id, "repair_apply", scope)
    server, _probe, _rev = server_and_probe(db, inv)
    repaired = ServerConfig.model_validate(repair.candidate_config)
    enqueue(db, workspace_id=inv.workspace_id, investigation_id=inv.id, kind="apply_repair",
            payload={"repair_id": str(repair.id), "file_path": approval.scope["file_path"],
                     "expected_hash": approval.scope["file_hash"], "server_name": server.name,
                     "entry": repaired.to_kiro_entry()},
            dedupe_key=f"apply:{repair.id}:{approval.id}", target="local")
    repair.apply_status = "applying"
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="repair.apply_requested", resource_type="repair",
          resource_id=repair.id, meta={"file_path": approval.scope["file_path"]})
    db.commit()
    return envelope(repair_out(repair))


@router.post("/repairs/{repair_id}/rollback", status_code=202)
def rollback(repair_id: uuid.UUID, body: RepairActionBody, p: Principal = Depends(current_principal),
             db: Session = Depends(get_db)) -> dict[str, Any]:
    _local_only(p)
    repair = owned(db, Repair, repair_id, p.workspace_id, "repair")
    inv = lock(db, repair.investigation_id)
    if repair.apply_status != "applied" or not repair.apply_details:
        raise conflict("There is no applied repair to roll back.")
    enqueue(db, workspace_id=inv.workspace_id, investigation_id=inv.id, kind="rollback_repair",
            payload={"repair_id": str(repair.id), "file_path": repair.apply_details["file_path"],
                     "backup_path": repair.apply_details["backup_path"],
                     "applied_hash": repair.apply_details["applied_hash"]},
            dedupe_key=f"rollback:{repair.id}:{repair.apply_details.get('applied_hash')}", target="local")
    repair.apply_status = "rolling_back"
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="repair.rollback_requested",
          resource_type="repair", resource_id=repair.id)
    db.commit()
    return envelope(repair_out(repair))
