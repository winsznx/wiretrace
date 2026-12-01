"""Private runner protocol: claim leased jobs, stream trials and events, complete transactionally."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import current_runner
from ..core import emit, expire_leases, lease_until, lock, now, transition
from ..db import get_db
from ..errors import ApiError, conflict, envelope
from ..models import Job, Runner
from ..service import complete_job, store_trial

router = APIRouter(prefix="/runner", tags=["runner-internal"])

CLAIM_STATE = {"baseline": "baseline_running"}


class HeartbeatBody(BaseModel):
    capabilities: dict[str, Any] = Field(default_factory=dict)
    versions: dict[str, Any] = Field(default_factory=dict)


class TrialBody(BaseModel):
    phase: str
    pair_index: int
    trial: dict[str, Any]
    details: dict[str, Any] = Field(default_factory=dict)
    redaction: dict[str, Any] = Field(default_factory=dict)
    experiment_id: str | None = None
    repair_id: str | None = None


class EventBody(BaseModel):
    type: Literal["experiment.started", "experiment.finished", "reduction.progress", "trial.started",
                  "trace.observed", "run.state"]
    payload: dict[str, Any] = Field(default_factory=dict)


class CompleteBody(BaseModel):
    status: Literal["done", "failed", "cancelled"]
    result: dict[str, Any] | None = None
    error: str | None = Field(default=None, max_length=4000)


@router.post("/heartbeat")
def heartbeat(body: HeartbeatBody, runner: Runner = Depends(current_runner),
              db: Session = Depends(get_db)) -> dict[str, Any]:
    runner = db.merge(runner)
    if body.capabilities:
        runner.capabilities = body.capabilities
    if body.versions:
        runner.versions = body.versions
    runner.last_seen_at = now()
    expire_leases(db)
    db.commit()
    return envelope({"ok": True})


def _owned_job(db: Session, runner: Runner, job_id: uuid.UUID, for_update: bool = True) -> Job:
    stmt = select(Job).where(Job.id == job_id)
    job = db.scalar(stmt.with_for_update() if for_update else stmt)
    if job is None or job.lease_owner != runner.id:
        raise ApiError(404, "not_found", "Not found", "This job is not leased to this runner.")
    if job.status != "leased":
        raise conflict(f"job is {job.status}; stale lease", code="stale_lease")
    return job


@router.post("/jobs/claim")
def claim(runner: Runner = Depends(current_runner), db: Session = Depends(get_db)) -> Any:
    expire_leases(db)
    active = db.scalar(select(Job).where(Job.lease_owner == runner.id, Job.status == "leased"))
    if active is not None:
        db.commit()
        return envelope({"job": _job_payload(active)})
    stmt = select(Job).where(Job.status == "queued")
    if runner.kind == "hosted":
        stmt = stmt.where(Job.target == "hosted")
    else:
        stmt = stmt.where(Job.target == "local", Job.workspace_id == runner.workspace_id)
    job = db.scalar(stmt.order_by(Job.created_at).limit(1).with_for_update(skip_locked=True))
    if job is None:
        db.commit()
        return Response(status_code=204)
    job.status = "leased"
    job.lease_owner = runner.id
    job.lease_expires_at = lease_until()
    job.attempts += 1
    if job.investigation_id:
        inv = lock(db, job.investigation_id)
        target_state = CLAIM_STATE.get(job.kind)
        if target_state and inv.state == "queued":
            transition(db, inv, target_state, reason=f"claimed by runner {runner.name}")
        emit(db, inv, "run.state", {"message": _running_message(job.kind), "job_id": str(job.id),
                                    "runner": runner.name, "version": inv.version})
    db.commit()
    return envelope({"job": _job_payload(job)})


def _running_message(kind: str) -> str:
    return {"baseline": "Running the reference probe and the Kiro probe.",
            "experiment": "Running the approved experiment.",
            "reduce": "Reducing the configuration while preserving the target failure.",
            "verify_repair": "Repeating the original and repaired probes.",
            "apply_repair": "Applying the approved repair locally.",
            "rollback_repair": "Rolling back the applied repair."}.get(kind, "Running.")


def _job_payload(job: Job) -> dict[str, Any]:
    return {"id": str(job.id), "kind": job.kind, "payload": job.payload,
            "investigation_id": str(job.investigation_id) if job.investigation_id else None,
            "lease_expires_at": job.lease_expires_at.isoformat() if job.lease_expires_at else None}


@router.post("/jobs/{job_id}/heartbeat")
def job_heartbeat(job_id: uuid.UUID, runner: Runner = Depends(current_runner),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    job = _owned_job(db, runner, job_id)
    job.lease_expires_at = lease_until()
    db.commit()
    return envelope({"cancel_requested": job.cancel_requested, "lease_expires_at": job.lease_expires_at.isoformat()})


@router.post("/jobs/{job_id}/trials")
def post_trial(job_id: uuid.UUID, body: TrialBody, runner: Runner = Depends(current_runner),
               db: Session = Depends(get_db)) -> dict[str, Any]:
    job = _owned_job(db, runner, job_id)
    job.lease_expires_at = lease_until()
    trial = store_trial(db, job, body.model_dump())
    db.commit()
    return envelope({"trial_id": str(trial.id), "cancel_requested": job.cancel_requested})


@router.post("/jobs/{job_id}/events")
def post_event(job_id: uuid.UUID, body: EventBody, runner: Runner = Depends(current_runner),
               db: Session = Depends(get_db)) -> dict[str, Any]:
    job = _owned_job(db, runner, job_id)
    job.lease_expires_at = lease_until()
    if job.investigation_id:
        inv = lock(db, job.investigation_id)
        emit(db, inv, body.type, body.payload)
    db.commit()
    return envelope({"cancel_requested": job.cancel_requested})


@router.post("/jobs/{job_id}/complete")
def complete(job_id: uuid.UUID, body: CompleteBody, runner: Runner = Depends(current_runner),
             db: Session = Depends(get_db)) -> dict[str, Any]:
    job = _owned_job(db, runner, job_id)
    status = "cancelled" if body.status == "cancelled" else body.status
    complete_job(db, job, status, body.result, body.error)
    db.commit()
    return envelope({"status": job.status})


