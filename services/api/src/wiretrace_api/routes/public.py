"""Read-only pages for runs their owner chose to share. No session required.

Only published runs are served. Evidence was redacted at capture. The server configuration is
included only for curated examples, so publishing a local run never exposes local paths or
environment values.
"""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import Principal, current_principal
from ..core import TERMINAL, audit, now
from ..db import get_db
from ..errors import conflict, envelope, not_found
from ..models import Experiment, Investigation, Repair, ServerRevision, TraceEventRow, Trial
from ..ratelimit import limit
from ..schemas import iso
from ..service import owned

router = APIRouter(tags=["public"])

SHAREABLE = TERMINAL | {"baseline_complete", "awaiting_repair_approval"}


@router.post("/investigations/{inv_id}/publish")
def publish(inv_id: uuid.UUID, p: Principal = Depends(current_principal),
            db: Session = Depends(get_db)) -> dict[str, Any]:
    inv = owned(db, Investigation, inv_id, p.workspace_id, "investigation")
    if inv.state not in SHAREABLE:
        raise conflict("Share a run after its comparison has finished.")
    if inv.published_at is None:
        inv.published_at = now()
        audit(db, workspace_id=p.workspace_id, actor=p.actor, action="investigation.publish",
              resource_type="investigation", resource_id=inv.id)
        db.commit()
    return envelope({"published_at": iso(inv.published_at), "path": f"/runs/{inv.id}"})


@router.delete("/investigations/{inv_id}/publish")
def unpublish(inv_id: uuid.UUID, p: Principal = Depends(current_principal),
              db: Session = Depends(get_db)) -> dict[str, Any]:
    inv = owned(db, Investigation, inv_id, p.workspace_id, "investigation")
    inv.published_at = None
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="investigation.unpublish",
          resource_type="investigation", resource_id=inv.id)
    db.commit()
    return envelope({"published_at": None})


def _published(db: Session, inv_id: uuid.UUID) -> Investigation:
    inv = db.get(Investigation, inv_id)
    if inv is None or inv.published_at is None:
        raise not_found("shared run")
    return inv


@router.get("/public/runs/{inv_id}")
def public_run(inv_id: uuid.UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    limit(f"public:{inv_id}", 600, 3600)
    inv = _published(db, inv_id)
    rev = db.get(ServerRevision, inv.server_revision_id)
    trials = db.scalars(select(Trial).where(Trial.investigation_id == inv.id).order_by(Trial.created_at)).all()
    repairs = db.scalars(select(Repair).where(Repair.investigation_id == inv.id)).all()
    experiments = db.scalars(select(Experiment).where(Experiment.investigation_id == inv.id)
                             .order_by(Experiment.seq)).all()
    curated = inv.origin == "curated"
    return envelope({
        "id": str(inv.id), "state": inv.state, "outcome": inv.outcome, "summary": inv.summary,
        "scenario_id": inv.scenario_id, "scenario_label": inv.scenario_label,
        "server_name": rev.config.get("name") if rev else None,
        "config": ({rev.config["name"]: {k: rev.config.get(k) for k in ("command", "args", "env", "timeout")}}
                   if curated and rev else None),
        "first_divergence": inv.first_divergence, "baseline_stable": inv.baseline_stable,
        "reduction": inv.reduction and {k: v for k, v in inv.reduction.items() if k != "steps"},
        "repairs": [{"diff": r.diff, "status": r.status,
                     "summary": (r.verification or {}).get("summary")} for r in repairs],
        "experiments": [{"label": x.label, "outcome": x.outcome, "kind": x.kind, "proposed_by": x.proposed_by}
                        for x in experiments],
        "trials": [{"id": str(t.id), "phase": t.phase, "pair_index": t.pair_index, "side": t.side, "code": t.code,
                    "reason": t.result.get("reason"), "stage": t.result.get("stage"),
                    "duration_ms": t.result.get("duration_ms"), "versions": t.result.get("versions"),
                    "protocol_version": t.result.get("protocol_version"),
                    "invocation_observed": t.result.get("invocation_observed"),
                    "notes": t.result.get("notes") or [],
                    "experiment_id": None, "repair_id": None} for t in trials],
        "created_at": iso(inv.created_at), "finished_at": iso(inv.finished_at),
        "published_at": iso(inv.published_at),
    })


@router.get("/public/runs/{inv_id}/traces")
def public_traces(inv_id: uuid.UUID, trial_id: uuid.UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    limit(f"public:{inv_id}", 600, 3600)
    inv = _published(db, inv_id)
    trial = db.get(Trial, trial_id)
    if trial is None or trial.investigation_id != inv.id:
        raise not_found("trial")
    rows = db.scalars(select(TraceEventRow).where(TraceEventRow.trial_id == trial.id)
                      .order_by(TraceEventRow.seq)).all()
    return envelope([{"id": e.id, "trial_id": str(e.trial_id), "seq": e.seq, "side": e.side, "source": e.source,
                      "stage": e.stage, "direction": e.direction, "method": e.method, "jsonrpc_id": e.jsonrpc_id,
                      "status": e.status, "mono_ns": e.mono_ns, "utc": e.utc, "bytes": e.bytes,
                      "truncated": e.truncated, "observed": e.observed, "summary": e.summary,
                      "payload": e.payload} for e in rows])
