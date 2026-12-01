from __future__ import annotations

import os
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session
from wiretrace_runner.canonical import sha256_bytes
from wiretrace_runner.contracts import ServerConfig
from wiretrace_runner.export import ExportBlocked, build_bundle, utc_now, verify_zip
from wiretrace_runner.secrets import load_local_secrets

from ..auth import Principal, current_principal
from ..core import TERMINAL, audit, emit, now
from ..db import get_db
from ..errors import ApiError, conflict, envelope, not_found
from ..models import Artifact, Experiment, Investigation, Repair, TraceEventRow, Trial
from ..schemas import artifact_out
from ..service import owned, server_and_probe
from ..settings import get_settings

router = APIRouter(tags=["artifacts"])


class ArtifactBody(BaseModel):
    kind: str = "reproduction_zip"


def _trace(db: Session, trial: Trial | None) -> list[dict[str, Any]]:
    if trial is None:
        return []
    rows = db.scalars(select(TraceEventRow).where(TraceEventRow.trial_id == trial.id)
                      .order_by(TraceEventRow.seq)).all()
    return [{"seq": e.seq, "side": e.side, "source": e.source, "stage": e.stage, "direction": e.direction,
             "method": e.method, "status": e.status, "mono_ns": e.mono_ns, "utc": e.utc, "bytes": e.bytes,
             "truncated": e.truncated, "observed": e.observed, "summary": e.summary, "payload": e.payload,
             "trial_id": str(trial.id)} for e in rows]


def evidence_snapshot(db: Session, inv: Investigation) -> dict[str, Any]:
    server, probe, rev = server_and_probe(db, inv)
    baseline = db.scalars(select(Trial).where(Trial.investigation_id == inv.id, Trial.phase == "baseline")
                          .order_by(Trial.created_at)).all()
    ref = next((t for t in baseline if t.side == "reference"), None)
    kiro = next((t for t in baseline if t.side == "kiro"), None)
    verified = db.scalar(select(Repair).where(Repair.investigation_id == inv.id, Repair.status == "verified"))
    proposed = verified or db.scalar(select(Repair).where(Repair.investigation_id == inv.id)
                                     .order_by(Repair.created_at))
    experiments = db.scalars(select(Experiment).where(Experiment.investigation_id == inv.id)
                             .order_by(Experiment.seq)).all()
    versions = (kiro.result.get("versions") if kiro else {}) or (ref.result.get("versions") if ref else {}) or {}
    environment = {**versions, "protocol_version": ref.result.get("protocol_version") if ref else None,
                   "platform": (kiro.details.get("platform") if kiro else None) or "recorded by runner",
                   "scenario": inv.scenario_id or "imported server"}
    observed = inv.summary or "No observations recorded."
    title_tool = probe.tool
    kiro_version = versions.get("kiro_cli", "unknown version")
    if inv.outcome == "failure_reproduced" or (inv.outcome == "repair_verified" and inv.failure_signature):
        title = f"MCP {title_tool} fails in Kiro {kiro_version}; reference probe passed"
    else:
        title = f"MCP investigation: {(inv.outcome or inv.state).replace('_', ' ')}"
    expect = "repair-pass" if verified else "target-failure"
    if not inv.failure_signature and not verified:
        raise conflict("Export needs a stable target failure or a verified repair. Complete an investigation first.",
                       "nothing_to_reproduce")
    repair_block = None
    if proposed:
        summary = (proposed.verification or {}).get("summary") or (
            "Repair proposed but not verified. It is included for review only.")
        repair_block = {"summary": summary, "diff": proposed.diff, "status": proposed.status}
    settings = get_settings()
    return {
        "generated_at": utc_now(),
        "scenario_label": inv.scenario_label,
        "expect": expect,
        "source_repo": settings.source_repo,
        "source_commit": settings.source_commit,
        "investigation": {"id": str(inv.id), "title": title, "summary": inv.summary, "observed": observed,
                          "outcome": inv.outcome, "failure_signature": inv.failure_signature,
                          "first_divergence": inv.first_divergence},
        "environment": environment,
        "server": server.model_dump(mode="json"),
        "config_redacted": {server.name: server.to_kiro_entry()},
        "probe": probe.model_dump(mode="json"),
        "config_hash": rev.config_hash,
        "probe_hash": probe.fingerprint(),
        "repaired_server": verified.candidate_config if verified else None,
        "reduced_config": ({server.name: ServerConfig.model_validate(inv.reduced_config).to_kiro_entry()}
                           if inv.reduced_config else None),
        "reference_trace": _trace(db, ref),
        "kiro_trace": _trace(db, kiro),
        "experiments": [{"label": x.label, "outcome": x.outcome, "cached": x.cached, "kind": x.kind,
                         "hypothesis": x.hypothesis, "proposed_by": x.proposed_by} for x in experiments],
        "reduction": inv.reduction and {k: v for k, v in inv.reduction.items() if k != "steps"},
        "repair": repair_block,
        "evidence": {"trials": [{"id": str(t.id), "side": t.side, "phase": t.phase, "code": t.code,
                                 "reason": t.result.get("reason"), "stage": t.result.get("stage")}
                                for t in db.scalars(select(Trial).where(Trial.investigation_id == inv.id))]},
        "required_secrets": server.secret_refs(),
        "redaction": {"trials": sum((t.redaction or {}).get("total", 0) for t in baseline)},
        "server_prerequisite": "wiretrace-status-fixture (installed with the Wiretrace runner)"
        if server.command == "wiretrace-status-fixture" else f"`{server.command}` available on PATH",
    }


def _artifact_dir() -> Path:
    path = Path(get_settings().artifact_dir).resolve()
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


@router.post("/investigations/{inv_id}/artifacts", status_code=201)
def create_artifact(inv_id: uuid.UUID, body: ArtifactBody, p: Principal = Depends(current_principal),
                    db: Session = Depends(get_db)) -> dict[str, Any]:
    inv = owned(db, Investigation, inv_id, p.workspace_id, "investigation")
    if inv.state not in TERMINAL and inv.state not in ("baseline_complete", "awaiting_repair_approval"):
        raise conflict("Complete an investigation to generate a report.")
    hours = p.workspace.retention_hours
    artifact = Artifact(workspace_id=p.workspace_id, investigation_id=inv.id, kind="reproduction_zip",
                        status="preparing", expires_at=now() + timedelta(hours=hours))
    db.add(artifact)
    db.flush()
    try:
        snapshot = evidence_snapshot(db, inv)
        known = list(load_local_secrets().values()) if not get_settings().hosted else []
        bundle = build_bundle(snapshot, known)
    except ExportBlocked as exc:
        artifact.status = "blocked"
        artifact.error = f"Export blocked: potential secret detected in {', '.join(exc.findings)}"
        audit(db, workspace_id=p.workspace_id, actor=p.actor, action="export.blocked", resource_type="artifact",
              resource_id=artifact.id, outcome="blocked", meta={"files": exc.findings})
        db.commit()
        raise ApiError(422, "export_blocked", "Export blocked: potential secret detected.",
                       f"Review {', '.join(exc.findings)} before exporting.") from exc
    data = bundle.zip_bytes()
    check = verify_zip(data)
    if not check["ok"]:
        artifact.status = "failed"
        artifact.error = "; ".join(check["problems"])
        db.commit()
        raise ApiError(500, "export_integrity", "Export failed", "The bundle failed its integrity check.")
    folder = _artifact_dir() / str(p.workspace_id)
    folder.mkdir(exist_ok=True, mode=0o700)
    path = folder / f"{artifact.id}.zip"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    artifact.object_key = f"{p.workspace_id}/{artifact.id}.zip"
    artifact.size = len(data)
    artifact.sha256 = sha256_bytes(data)
    artifact.manifest = bundle.manifest
    artifact.report_md = bundle.files["REPORT.md"].decode()
    artifact.redaction = snapshot["redaction"]
    artifact.status = "ready"
    emit(db, inv, "artifact.ready", {"artifact_id": str(artifact.id), "sha256": artifact.sha256}) \
        if inv.state not in TERMINAL else None
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="export.create", resource_type="artifact",
          resource_id=artifact.id, meta={"sha256": artifact.sha256, "size": artifact.size})
    db.commit()
    return envelope({**artifact_out(artifact), "message": "Reproduction package ready. Review before sharing.",
                     "files": {k: v.decode("utf-8", "replace") for k, v in bundle.files.items()
                               if k.endswith((".md", ".json", ".patch", ".sh", ".ts"))}})


@router.get("/investigations/{inv_id}/artifacts")
def list_for_investigation(inv_id: uuid.UUID, p: Principal = Depends(current_principal),
                           db: Session = Depends(get_db)) -> dict[str, Any]:
    inv = owned(db, Investigation, inv_id, p.workspace_id, "investigation")
    rows = db.scalars(select(Artifact).where(Artifact.investigation_id == inv.id)
                      .order_by(Artifact.created_at.desc())).all()
    return envelope([artifact_out(a) for a in rows])


@router.get("/reports")
def list_reports(p: Principal = Depends(current_principal), db: Session = Depends(get_db),
                 status: str | None = None, limit: int = Query(default=50, le=100)) -> dict[str, Any]:
    stmt = select(Artifact).where(Artifact.workspace_id == p.workspace_id)
    if status:
        stmt = stmt.where(Artifact.status == status)
    rows = db.scalars(stmt.order_by(Artifact.created_at.desc()).limit(limit)).all()
    return envelope([artifact_out(a) for a in rows])


@router.get("/artifacts/{artifact_id}")
def get_artifact(artifact_id: uuid.UUID, p: Principal = Depends(current_principal),
                 db: Session = Depends(get_db)) -> dict[str, Any]:
    return envelope(artifact_out(owned(db, Artifact, artifact_id, p.workspace_id, "artifact")))


@router.get("/artifacts/{artifact_id}/download")
def download(artifact_id: uuid.UUID, p: Principal = Depends(current_principal),
             db: Session = Depends(get_db)) -> FileResponse:
    artifact = owned(db, Artifact, artifact_id, p.workspace_id, "artifact")
    if artifact.status != "ready" or not artifact.object_key:
        raise conflict("This artifact is not ready.")
    if artifact.expires_at and artifact.expires_at < now():
        raise ApiError(410, "artifact_expired", "Artifact expired", "This artifact expired. Generate a new one.")
    base = _artifact_dir()
    path = (base / artifact.object_key).resolve()
    if base not in path.parents or not path.is_file():
        raise not_found("artifact")
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="export.download", resource_type="artifact",
          resource_id=artifact.id)
    db.commit()
    return FileResponse(path, media_type="application/zip",
                        filename=f"wiretrace-reproduction-{str(artifact.investigation_id)[:8]}.zip",
                        headers={"X-Content-SHA256": artifact.sha256 or "", "Cache-Control": "no-store"})
