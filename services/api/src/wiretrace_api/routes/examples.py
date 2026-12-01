from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session
from wiretrace_runner.contracts import ProbeSpec, ServerConfig

from ..auth import Principal, current_principal
from ..catalog import load_catalog, scenario
from ..core import audit
from ..db import get_db
from ..errors import envelope, not_found
from ..models import Probe, Runner, Server, ServerRevision
from ..ratelimit import limit
from ..schemas import investigation_out
from ..service import create_investigation
from ..settings import get_settings
from .runners import runner_fresh

router = APIRouter(tags=["examples"])


def _available(db: Session, p: Principal) -> tuple[bool, str]:
    if get_settings().hosted and p.workspace.mode != "local":
        ok = any(runner_fresh(r) for r in db.scalars(select(Runner).where(Runner.kind == "hosted",
                                                                          Runner.revoked_at.is_(None))))
        return ok, "" if ok else "Live examples are temporarily unavailable. Try again or run locally."
    ok = any(runner_fresh(r) for r in db.scalars(select(Runner).where(Runner.workspace_id == p.workspace_id,
                                                                      Runner.revoked_at.is_(None))))
    return ok, "" if ok else "Example prerequisites unavailable. Start the local runner to run examples."


def _public(s: dict[str, Any]) -> dict[str, Any]:
    server = ServerConfig.model_validate(s["server"])
    return {"id": s["id"], "title": s["title"], "label": s["label"], "summary": s["summary"],
            "inspired_by": s.get("inspired_by"), "expected_outcome": s["expected_outcome"],
            "config": {server.name: server.to_kiro_entry()}, "probe": s["probe"], "cost_note": s.get("cost_note")}


@router.get("/examples")
def list_examples(p: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    ok, reason = _available(db, p)
    return envelope([_public(s) for s in load_catalog()["scenarios"]], available=ok, unavailable_reason=reason,
                    catalog_digest=load_catalog()["digest"])


@router.get("/examples/{scenario_id}")
def get_example(scenario_id: str, p: Principal = Depends(current_principal),
                db: Session = Depends(get_db)) -> dict[str, Any]:
    s = scenario(scenario_id)
    if s is None:
        raise not_found("example")
    ok, reason = _available(db, p)
    return envelope(_public(s), available=ok, unavailable_reason=reason)


@router.post("/examples/{scenario_id}/run", status_code=201)
def run_example(scenario_id: str, p: Principal = Depends(current_principal),
                db: Session = Depends(get_db)) -> dict[str, Any]:
    s = scenario(scenario_id)
    if s is None:
        raise not_found("example")
    limit(f"example:{p.workspace_id}", 20, 3600)
    config = ServerConfig.model_validate(s["server"])
    server = db.scalar(select(Server).where(Server.workspace_id == p.workspace_id, Server.scenario_id == s["id"],
                                            Server.origin == "curated"))
    if server is None:
        server = Server(workspace_id=p.workspace_id, name=config.name, origin="curated", scenario_id=s["id"],
                        description=s["summary"])
        db.add(server)
        db.flush()
    rev = db.get(ServerRevision, server.active_revision_id) if server.active_revision_id else None
    if rev is None or rev.config_hash != config.fingerprint():
        number = (rev.revision + 1) if rev else 1
        rev = ServerRevision(workspace_id=p.workspace_id, server_id=server.id, revision=number,
                             config=config.model_dump(mode="json"), config_hash=config.fingerprint(),
                             secret_refs=[], transport=config.transport,
                             optional_arg_groups=s.get("optional_arg_groups", []),
                             provenance={"source": "catalog", "scenario": s["id"],
                                         "catalog_digest": load_catalog()["digest"]})
        db.add(rev)
        db.flush()
        server.active_revision_id = rev.id
    spec = ProbeSpec.model_validate(s["probe"])
    probe = db.scalar(select(Probe).where(Probe.server_revision_id == rev.id, Probe.probe_hash == spec.fingerprint()))
    if probe is None:
        probe = Probe(workspace_id=p.workspace_id, server_revision_id=rev.id, spec=spec.model_dump(),
                      probe_hash=spec.fingerprint(), read_only_confirmed=True)
        db.add(probe)
        db.flush()
    inv = create_investigation(db, p.workspace_id, probe, None, "curated", s["id"], s["label"])
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="example.run", resource_type="investigation",
          resource_id=inv.id, meta={"scenario": s["id"]})
    db.commit()
    return envelope(investigation_out(inv, config.name))
