"""Investigation state machine, run events, audit and the job queue."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .errors import ApiError, conflict
from .models import AuditEvent, Investigation, Job, RunEvent
from .settings import get_settings

TRANSITIONS: dict[str, set[str]] = {
    "draft": {"validating", "awaiting_approval", "cancelled"},
    "validating": {"awaiting_approval", "blocked"},
    "awaiting_approval": {"queued", "blocked", "cancelled", "completed"},
    "blocked": {"awaiting_approval", "cancelled"},
    "queued": {"baseline_running", "cancel_requested", "cancelled", "interrupted", "failed", "blocked"},
    "baseline_running": {"comparing", "cancel_requested", "interrupted", "failed", "blocked"},
    "comparing": {"baseline_complete", "completed", "failed"},
    "baseline_complete": {"investigating", "reducing", "awaiting_repair_approval", "verifying_repair", "completed",
                          "cancel_requested"},
    "investigating": {"reducing", "baseline_complete", "awaiting_repair_approval", "cancel_requested", "interrupted",
                      "failed"},
    "reducing": {"baseline_complete", "awaiting_repair_approval", "cancel_requested", "interrupted", "failed"},
    "awaiting_repair_approval": {"verifying_repair", "completed", "cancel_requested", "investigating", "reducing"},
    "verifying_repair": {"awaiting_repair_approval", "completed", "cancel_requested", "interrupted", "failed"},
    "cancel_requested": {"cancelled"},
    "completed": set(),
    "cancelled": set(),
    "failed": set(),
    "interrupted": set(),
}
TERMINAL = {"completed", "cancelled", "failed", "interrupted"}
ACTIVE = {"queued", "baseline_running", "comparing", "investigating", "reducing", "verifying_repair",
          "cancel_requested"}


def now() -> datetime:
    return datetime.now(UTC)


def lock(db: Session, inv_id: uuid.UUID) -> Investigation:
    inv = db.scalar(select(Investigation).where(Investigation.id == inv_id).with_for_update())
    if inv is None:
        raise ApiError(404, "not_found", "Not found", "This investigation could not be found.")
    return inv


def emit(db: Session, inv: Investigation, type_: str, payload: dict[str, Any]) -> RunEvent:
    last = db.scalar(select(func.max(RunEvent.seq)).where(RunEvent.investigation_id == inv.id)) or 0
    event = RunEvent(workspace_id=inv.workspace_id, investigation_id=inv.id, seq=last + 1, type=type_,
                     payload=payload, state_version=inv.version)
    db.add(event)
    db.flush()
    return event


def transition(db: Session, inv: Investigation, new_state: str, *, expected_version: int | None = None,
               reason: str = "") -> None:
    """Compare-and-swap state transition, recorded as a `run.state` event in the same transaction."""
    if expected_version is not None and inv.version != expected_version:
        raise conflict(f"investigation changed (version {inv.version}, expected {expected_version}); reload",
                       code="version_conflict")
    if new_state == inv.state:
        return
    if new_state not in TRANSITIONS.get(inv.state, set()):
        raise conflict(f"cannot move from {inv.state} to {new_state}", code="invalid_transition")
    previous = inv.state
    inv.state = new_state
    inv.version += 1
    if new_state == "baseline_running" and inv.started_at is None:
        inv.started_at = now()
    if new_state in TERMINAL:
        inv.finished_at = now()
    emit(db, inv, "run.state", {"from": previous, "to": new_state, "reason": reason, "version": inv.version})


def audit(db: Session, *, workspace_id: uuid.UUID | None, actor: str, action: str, resource_type: str,
          resource_id: Any = None, outcome: str = "ok", reason: str = "", meta: dict[str, Any] | None = None) -> None:
    from .errors import request_id

    db.add(AuditEvent(workspace_id=workspace_id, actor=actor, action=action, resource_type=resource_type,
                      resource_id=str(resource_id) if resource_id else None, outcome=outcome, reason=reason,
                      meta=meta or {}, correlation_id=request_id()))


def enqueue(db: Session, *, workspace_id: uuid.UUID, investigation_id: uuid.UUID | None, kind: str,
            payload: dict[str, Any], dedupe_key: str, target: str = "local") -> Job:
    existing = db.scalar(select(Job).where(Job.dedupe_key == dedupe_key))
    if existing is not None:
        return existing
    settings = get_settings()
    queued = db.scalar(select(func.count()).select_from(Job).where(Job.status.in_(("queued", "leased")))) or 0
    if queued >= settings.wiretrace_queue_limit:
        retry = 60
        raise ApiError(429, "queue_full", "Run limit reached",
                       f"Run limit reached. Try again after {retry} seconds.", headers={"Retry-After": str(retry)})
    job = Job(workspace_id=workspace_id, investigation_id=investigation_id, kind=kind, payload=payload,
              dedupe_key=dedupe_key, target=target)
    db.add(job)
    db.flush()
    return job


def expire_leases(db: Session) -> list[Job]:
    """Jobs whose runner stopped heartbeating become `interrupted`; they are never replayed blindly."""
    stale = list(db.scalars(select(Job).where(Job.status == "leased", Job.lease_expires_at < now())
                            .with_for_update(skip_locked=True)))
    for job in stale:
        job.status = "interrupted"
        job.finished_at = now()
        job.error = "runner lease expired during execution; external effects are ambiguous"
        if job.investigation_id:
            inv = lock(db, job.investigation_id)
            if inv.state not in TERMINAL:
                emit(db, inv, "run.error", {"message": "The runner stopped responding. Retry creates a new run.",
                                            "job_id": str(job.id)})
                if "interrupted" in TRANSITIONS.get(inv.state, set()):
                    transition(db, inv, "interrupted", reason="runner lease expired")
    return stale


def lease_until() -> datetime:
    return now() + timedelta(seconds=get_settings().wiretrace_job_lease_seconds)


def cancel_jobs(db: Session, investigation_id: uuid.UUID) -> int:
    result = db.execute(update(Job).where(Job.investigation_id == investigation_id, Job.status == "queued")
                        .values(status="cancelled", finished_at=now()))
    db.execute(update(Job).where(Job.investigation_id == investigation_id, Job.status == "leased")
               .values(cancel_requested=True))
    return int(getattr(result, "rowcount", 0) or 0)
