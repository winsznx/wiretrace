from __future__ import annotations

import io
import json
import zipfile
from collections import Counter
from typing import Any

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import COOKIE, Principal, current_principal
from ..core import ACTIVE, audit, now
from ..db import get_db
from ..errors import conflict, envelope
from ..models import Approval, Artifact, Experiment, Investigation, Monitor, Probe, Repair, Server, Trial
from ..schemas import SettingsBody, experiment_out, investigation_out, iso
from ..settings import get_settings

router = APIRouter(tags=["workspace"])


def _server_name(db: Session, inv: Investigation) -> str | None:
    from ..models import ServerRevision

    rev = db.get(ServerRevision, inv.server_revision_id)
    return rev.config.get("name") if rev else None


@router.get("/overview")
def overview(p: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    ws = p.workspace_id
    states = dict(db.execute(select(Investigation.state, func.count()).where(Investigation.workspace_id == ws)
                             .group_by(Investigation.state)).all())
    outcomes = dict(db.execute(select(Investigation.outcome, func.count()).where(
        Investigation.workspace_id == ws, Investigation.outcome.is_not(None)).group_by(Investigation.outcome)).all())
    recent = db.scalars(select(Investigation).where(Investigation.workspace_id == ws)
                        .order_by(Investigation.created_at.desc()).limit(8)).all()
    servers = db.scalar(select(func.count()).select_from(Server).where(Server.workspace_id == ws,
                                                                       Server.archived_at.is_(None))) or 0
    monitors = db.scalars(select(Monitor).where(Monitor.workspace_id == ws, Monitor.status != "deleted")).all()
    return envelope({
        "state_counts": states, "outcome_counts": outcomes,
        "active": sum(v for k, v in states.items() if k in ACTIVE),
        "servers": servers,
        "recent": [investigation_out(i, _server_name(db, i)) for i in recent],
        "monitors": [{"id": str(m.id), "name": m.name, "status": m.status, "last_outcome": m.last_outcome,
                      "next_due_at": iso(m.next_due_at)} for m in monitors],
    })


@router.get("/experiments")
def all_experiments(p: Principal = Depends(current_principal), db: Session = Depends(get_db),
                    outcome: str | None = None, limit: int = Query(default=50, le=100)) -> dict[str, Any]:
    stmt = select(Experiment).where(Experiment.workspace_id == p.workspace_id)
    if outcome:
        stmt = stmt.where(Experiment.outcome == outcome)
    rows = db.scalars(stmt.order_by(Experiment.created_at.desc()).limit(limit)).all()
    return envelope([experiment_out(x) for x in rows])


@router.get("/traces")
def all_traces(p: Principal = Depends(current_principal), db: Session = Depends(get_db),
               side: str | None = None, limit: int = Query(default=50, le=100)) -> dict[str, Any]:
    stmt = select(Trial).where(Trial.workspace_id == p.workspace_id)
    if side:
        stmt = stmt.where(Trial.side == side)
    rows = db.scalars(stmt.order_by(Trial.created_at.desc()).limit(limit)).all()
    return envelope([{"id": str(t.id), "investigation_id": str(t.investigation_id), "side": t.side,
                      "phase": t.phase, "code": t.code, "reason": t.result.get("reason"),
                      "stage": t.result.get("stage"), "duration_ms": t.result.get("duration_ms"),
                      "created_at": iso(t.created_at)} for t in rows])


@router.get("/evidence")
def evidence(p: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Measured aggregates computed from stored trials. Misses are counted, never hidden."""
    ws = p.workspace_id
    invs = db.scalars(select(Investigation).where(Investigation.workspace_id == ws)).all()
    trials = db.scalars(select(Trial).where(Trial.workspace_id == ws)).all()
    repairs = db.scalars(select(Repair).where(Repair.workspace_id == ws)).all()
    by_scenario: dict[str, Counter[str]] = {}
    for inv in invs:
        if inv.outcome:
            by_scenario.setdefault(inv.scenario_id or "imported", Counter())[inv.outcome] += 1
    kiro = [t for t in trials if t.side == "kiro"]
    durations = sorted(t.result.get("duration_ms", 0) for t in kiro if t.result.get("duration_ms"))
    median = durations[len(durations) // 2] if durations else None
    env_matrix = Counter(
        (t.result.get("versions", {}).get("kiro_cli", "unknown"), t.result.get("versions", {}).get("mcp_sdk", "?"),
         t.result.get("protocol_version") or "unknown") for t in trials)
    reductions = [i.reduction for i in invs if i.reduction]
    return envelope({
        "investigations": len(invs),
        "trials": {"total": len(trials), "by_code": dict(Counter(t.code for t in trials)),
                   "kiro_by_code": dict(Counter(t.code for t in kiro)),
                   "unresolved_reasons": dict(Counter(t.result.get("failure_class") for t in trials
                                                      if t.code == "UNRESOLVED"))},
        "outcomes_by_scenario": {k: dict(v) for k, v in by_scenario.items()},
        "repairs": {"proposed": len(repairs), "verified": sum(1 for r in repairs if r.status == "verified"),
                    "unverified": sum(1 for r in repairs if r.status == "unverified"),
                    "rejected": sum(1 for r in repairs if r.status == "rejected")},
        "reductions": [{"original": r["original_count"], "final": r["original_count"] - r["removed_count"],
                        "status": r["status"], "tests": r["tests_attempted"], "unresolved": r["unresolved"]}
                       for r in reductions],
        "kiro_trial_median_ms": median,
        "environment_matrix": [{"kiro_cli": k, "mcp_sdk": s, "protocol": pv, "trials": n}
                               for (k, s, pv), n in env_matrix.most_common()],
        "build": {"commit": get_settings().source_commit, "repo": get_settings().source_repo},
    })


@router.get("/settings")
def get_settings_route(p: Principal = Depends(current_principal)) -> dict[str, Any]:
    from wiretrace_runner.secrets import known_names

    names = known_names() if not get_settings().hosted else []
    return envelope({"workspace": {"id": str(p.workspace_id), "name": p.workspace.name, "mode": p.workspace.mode},
                     "retention_hours": p.workspace.retention_hours, "preferences": p.workspace.settings,
                     "local_secret_names": names, "message": "No credential values are stored here."})


@router.patch("/settings")
def patch_settings(body: SettingsBody, p: Principal = Depends(current_principal),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    ws = db.merge(p.workspace)
    if body.retention_hours is not None:
        if ws.mode == "guest" and body.retention_hours > 24:
            raise conflict("Guest workspaces keep data for at most 24 hours.")
        ws.retention_hours = body.retention_hours
    prefs = dict(ws.settings or {})
    for key in ("default_max_pairs", "default_trial_seconds", "theme"):
        value = getattr(body, key)
        if value is not None:
            prefs[key] = value
    ws.settings = prefs
    audit(db, workspace_id=ws.id, actor=p.actor, action="settings.update", resource_type="workspace",
          resource_id=ws.id, meta=body.model_dump(exclude_none=True))
    db.commit()
    return envelope({"message": "Settings saved.", "retention_hours": ws.retention_hours, "preferences": prefs})


@router.post("/settings/approvals/revoke")
def revoke_approvals(p: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.scalars(select(Approval).where(Approval.workspace_id == p.workspace_id,
                                             Approval.revoked_at.is_(None), Approval.consumed_at.is_(None))).all()
    for row in rows:
        row.revoked_at = now()
    for mon in db.scalars(select(Monitor).where(Monitor.workspace_id == p.workspace_id, Monitor.status == "active")):
        mon.status, mon.status_reason = "blocked", "approvals revoked by operator"
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="approvals.revoke_all", resource_type="workspace",
          meta={"count": len(rows)})
    db.commit()
    return envelope({"revoked": len(rows)})


@router.get("/workspace/export")
def export_workspace(p: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> Response:
    ws = p.workspace_id
    payload = {
        "servers": [{"id": str(s.id), "name": s.name} for s in db.scalars(select(Server).where(
            Server.workspace_id == ws))],
        "probes": [{"id": str(x.id), "spec": x.spec}
                   for x in db.scalars(select(Probe).where(Probe.workspace_id == ws))],
        "investigations": [investigation_out(i) for i in db.scalars(select(Investigation).where(
            Investigation.workspace_id == ws))],
        "artifacts": [{"id": str(a.id), "sha256": a.sha256, "status": a.status} for a in db.scalars(
            select(Artifact).where(Artifact.workspace_id == ws))],
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("workspace.json", json.dumps(payload, indent=2, sort_keys=True))
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": "attachment; filename=wiretrace-workspace.zip"})


@router.delete("/workspace")
def delete_workspace(response: Response, p: Principal = Depends(current_principal),
                     db: Session = Depends(get_db)) -> dict[str, Any]:
    active = db.scalar(select(func.count()).select_from(Investigation).where(
        Investigation.workspace_id == p.workspace_id, Investigation.state.in_(ACTIVE))) or 0
    if active:
        raise conflict(f"{active} investigations are still running. Cancel them first.")
    from ..routes.artifacts import _artifact_dir

    folder = _artifact_dir() / str(p.workspace_id)
    if folder.is_dir():
        for path in folder.glob("*.zip"):
            path.unlink(missing_ok=True)
    ws = db.merge(p.workspace)
    audit(db, workspace_id=None, actor=p.actor, action="workspace.delete", resource_type="workspace",
          resource_id=ws.id)
    db.delete(ws)
    db.commit()
    response.delete_cookie(COOKIE, path="/")
    return envelope({"deleted": True})
