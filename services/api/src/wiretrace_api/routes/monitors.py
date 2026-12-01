from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import Principal, current_principal
from ..core import TERMINAL, audit, now
from ..db import get_db
from ..errors import conflict, envelope, forbidden
from ..models import Approval, Investigation, Monitor, MonitorRun, Probe, ServerRevision
from ..schemas import MonitorBody, MonitorPatchBody, investigation_out, monitor_out, monitor_run_out
from ..service import create_investigation, owned, record_approval, start_baseline

router = APIRouter(tags=["monitors"])


def next_due(schedule: str) -> Any:
    if schedule == "hourly":
        return now() + timedelta(hours=1)
    if schedule.startswith("every_"):
        return now() + timedelta(seconds=int(schedule[6:-1]))
    return now() + timedelta(days=1)


@router.post("/monitors", status_code=201)
def create_monitor(body: MonitorBody, p: Principal = Depends(current_principal),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    inv = owned(db, Investigation, body.baseline_investigation_id, p.workspace_id, "investigation")
    if inv.state not in TERMINAL or inv.outcome in (None, "inconclusive", "cancelled"):
        raise conflict("Save a completed investigation with a conclusive baseline as a monitor.")
    probe = db.get(Probe, inv.probe_id)
    if probe is None or not probe.read_only_confirmed:
        raise forbidden("Only approved read-only probes can be monitored.")
    expected = {"outcome": inv.outcome if inv.outcome != "repair_verified" else "failure_reproduced",
                "signature": inv.failure_signature}
    monitor = Monitor(workspace_id=p.workspace_id, probe_id=probe.id, baseline_investigation_id=inv.id,
                      name=body.name, expected=expected, schedule=body.schedule, timezone=body.timezone,
                      scope_hash=inv.scope_hash, next_due_at=next_due(body.schedule))
    db.add(monitor)
    db.flush()
    db.add(Approval(workspace_id=p.workspace_id, monitor_id=monitor.id, type="monitor", actor=p.actor,
                    scope_hash=inv.scope_hash, scope={"probe_id": str(probe.id), "schedule": body.schedule},
                    decision="approved", expires_at=now() + timedelta(days=90)))
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="monitor.create", resource_type="monitor",
          resource_id=monitor.id)
    db.commit()
    return envelope(monitor_out(monitor))


@router.get("/monitors")
def list_monitors(p: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.scalars(select(Monitor).where(Monitor.workspace_id == p.workspace_id, Monitor.status != "deleted")
                      .order_by(Monitor.created_at.desc())).all()
    return envelope([monitor_out(m) for m in rows])


@router.get("/monitors/{monitor_id}")
def get_monitor(monitor_id: uuid.UUID, p: Principal = Depends(current_principal),
                db: Session = Depends(get_db)) -> dict[str, Any]:
    mon = owned(db, Monitor, monitor_id, p.workspace_id, "monitor")
    runs = db.scalars(select(MonitorRun).where(MonitorRun.monitor_id == mon.id)
                      .order_by(MonitorRun.created_at.desc()).limit(50)).all()
    return envelope({**monitor_out(mon), "runs": [monitor_run_out(r) for r in runs]})


@router.patch("/monitors/{monitor_id}")
def patch_monitor(monitor_id: uuid.UUID, body: MonitorPatchBody, p: Principal = Depends(current_principal),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    mon = owned(db, Monitor, monitor_id, p.workspace_id, "monitor")
    if mon.status in ("deleted",):
        raise conflict("This monitor was deleted.")
    if body.status == "paused":
        mon.status = "paused"
        mon.status_reason = f"paused by {p.actor}"
    elif body.status == "active":
        if mon.status == "blocked":
            raise forbidden("This monitor is blocked because its configuration or approval changed. Create a new "
                            "monitor from a fresh investigation.", "monitor_blocked")
        mon.status = "active"
        mon.status_reason = ""
        mon.next_due_at = next_due(mon.schedule)
    if body.native_bot_id is not None:
        mon.native_bot_id = body.native_bot_id
    if body.native_cron_name is not None:
        mon.native_cron_name = body.native_cron_name
    if body.schedule:
        mon.schedule = body.schedule
        mon.next_due_at = next_due(body.schedule)
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="monitor.update", resource_type="monitor",
          resource_id=mon.id, meta=body.model_dump(exclude_none=True))
    db.commit()
    return envelope(monitor_out(mon))


@router.delete("/monitors/{monitor_id}")
def delete_monitor(monitor_id: uuid.UUID, p: Principal = Depends(current_principal),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    mon = owned(db, Monitor, monitor_id, p.workspace_id, "monitor")
    mon.status = "deleted"
    for appr in db.scalars(select(Approval).where(Approval.monitor_id == mon.id, Approval.revoked_at.is_(None))):
        appr.revoked_at = now()
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="monitor.delete", resource_type="monitor",
          resource_id=mon.id)
    db.commit()
    return envelope({"deleted": True})


class RunBody(BaseModel):
    trigger_instance: str | None = Field(default=None, max_length=200)


def trigger_monitor(db: Session, mon: Monitor, actor: str, trigger_instance: str, scope_hash: str | None
                    ) -> dict[str, Any]:
    if mon.status != "active":
        raise conflict(f"Monitor {mon.status}: {mon.status_reason or 'not active'}", "monitor_not_active")
    if scope_hash is not None and scope_hash != mon.scope_hash:
        raise forbidden("The scope hash does not match this monitor's approved probe.", "monitor_scope_mismatch")
    existing = db.scalar(select(MonitorRun).where(MonitorRun.monitor_id == mon.id,
                                                  MonitorRun.trigger_instance == trigger_instance))
    if existing is not None:
        return {"deduplicated": True, "run": monitor_run_out(existing)}
    approval = db.scalar(select(Approval).where(Approval.monitor_id == mon.id, Approval.type == "monitor",
                                                Approval.revoked_at.is_(None), Approval.decision == "approved"))
    if approval is None or approval.expires_at < now():
        mon.status, mon.status_reason = "blocked", "monitor approval expired or was revoked"
        db.commit()
        raise forbidden("Monitor paused: configuration or authorization changed.", "monitor_blocked")
    probe = db.get(Probe, mon.probe_id)
    baseline = db.get(Investigation, mon.baseline_investigation_id)
    assert probe is not None and baseline is not None
    rev = db.get(ServerRevision, probe.server_revision_id)
    inv = create_investigation(db, mon.workspace_id, probe, baseline.budget, baseline.origin, baseline.scenario_id,
                               baseline.scenario_label, parent_id=baseline.id)
    if inv.scope_hash != mon.scope_hash or rev is None:
        mon.status, mon.status_reason = "blocked", "configuration or permissions changed since approval"
        from ..core import transition

        transition(db, inv, "blocked", reason="monitor scope changed")
        db.commit()
        raise forbidden("Monitor paused: configuration or authorization changed.", "monitor_blocked")
    run = MonitorRun(workspace_id=mon.workspace_id, monitor_id=mon.id, trigger_instance=trigger_instance,
                     triggered_by=actor, investigation_id=inv.id, status="running")
    db.add(run)
    db.flush()
    record_approval(db, inv, f"monitor:{mon.id}", "baseline", inv.scope_hash, "approved",
                    {"monitor_id": str(mon.id), "standing_approval": str(approval.id)})
    job = start_baseline(db, inv, f"monitor:{mon.id}")
    job.payload = {**job.payload, "monitor_run_id": str(run.id)}
    mon.last_run_at = now()
    mon.next_due_at = next_due(mon.schedule)
    audit(db, workspace_id=mon.workspace_id, actor=actor, action="monitor.run", resource_type="monitor",
          resource_id=mon.id, meta={"trigger_instance": trigger_instance, "investigation_id": str(inv.id)})
    db.commit()
    return {"deduplicated": False, "run": monitor_run_out(run), "investigation": investigation_out(inv)}


@router.post("/monitors/{monitor_id}/run", status_code=202)
def run_now(monitor_id: uuid.UUID, body: RunBody, p: Principal = Depends(current_principal),
            db: Session = Depends(get_db)) -> dict[str, Any]:
    mon = owned(db, Monitor, monitor_id, p.workspace_id, "monitor")
    instance = body.trigger_instance or f"manual:{now().isoformat(timespec='seconds')}"
    return envelope(trigger_monitor(db, mon, p.actor, instance, None))


@router.get("/monitors/{monitor_id}/runs")
def runs(monitor_id: uuid.UUID, p: Principal = Depends(current_principal),
         db: Session = Depends(get_db)) -> dict[str, Any]:
    mon = owned(db, Monitor, monitor_id, p.workspace_id, "monitor")
    rows = db.scalars(select(MonitorRun).where(MonitorRun.monitor_id == mon.id)
                      .order_by(MonitorRun.created_at.desc()).limit(100)).all()
    return envelope([monitor_run_out(r) for r in rows])
