from __future__ import annotations

import uuid
from datetime import timedelta
from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import Principal, current_principal, new_token, token_hash
from ..core import audit, now
from ..db import get_db
from ..errors import ApiError, envelope, not_found
from ..models import CrewLink, Job, PairingToken, Runner, Workspace
from ..ratelimit import limit
from ..schemas import iso, runner_out
from ..settings import get_settings

router = APIRouter(tags=["runners"])

PAIRING_TTL = timedelta(minutes=10)
HEARTBEAT_FRESH_SECONDS = 30


class PairingRequest(BaseModel):
    purpose: str = Field(default="runner", pattern="^(runner|crew)$")


class PairBody(BaseModel):
    pairing_token: str = Field(min_length=10, max_length=200)
    name: str = Field(min_length=1, max_length=120)
    platform: str = Field(default="", max_length=120)
    capabilities: dict[str, Any] = Field(default_factory=dict)
    versions: dict[str, Any] = Field(default_factory=dict)


class HostedPairBody(BaseModel):
    pairing_secret: str
    name: str = Field(min_length=1, max_length=120)
    platform: str = Field(default="", max_length=120)


@router.post("/runners/pairing-tokens")
def create_pairing_token(body: PairingRequest, p: Principal = Depends(current_principal),
                         db: Session = Depends(get_db)) -> dict[str, Any]:
    if get_settings().hosted and p.workspace.mode != "local":
        raise ApiError(403, "local_only", "Forbidden", "Hosted guests use curated examples and cannot pair runners.")
    raw = new_token("wtp")
    db.add(PairingToken(workspace_id=p.workspace_id, token_hash=token_hash(raw), purpose=body.purpose,
                        expires_at=now() + PAIRING_TTL))
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="pairing_token.create", resource_type="pairing",
          meta={"purpose": body.purpose})
    db.commit()
    cmd = (f"wiretrace runner --api {get_settings().api_base_url} --token {raw}" if body.purpose == "runner"
           else raw)
    return envelope({"pairing_token": raw, "expires_at": iso(now() + PAIRING_TTL), "purpose": body.purpose,
                     "command": cmd})


def _consume(db: Session, raw: str, purpose: str) -> PairingToken:
    tok = db.scalar(select(PairingToken).where(PairingToken.token_hash == token_hash(raw)).with_for_update())
    if tok is None or tok.purpose != purpose or tok.used_at is not None or tok.expires_at < now():
        raise ApiError(401, "pairing_invalid", "Pairing failed", "This pairing token is invalid, used or expired.")
    tok.used_at = now()
    return tok


@router.post("/runners/pair")
def pair_runner(body: PairBody, request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    limit(f"pair:{request.client.host if request.client else ''}", 20, 600)
    tok = _consume(db, body.pairing_token, "runner")
    raw = new_token("wtr")
    runner = Runner(workspace_id=tok.workspace_id, kind="local", name=body.name, platform=body.platform,
                    key_hash=token_hash(raw), capabilities=body.capabilities, versions=body.versions,
                    last_seen_at=now())
    db.add(runner)
    db.flush()
    audit(db, workspace_id=tok.workspace_id, actor="runner", action="runner.pair", resource_type="runner",
          resource_id=runner.id, meta={"name": body.name, "platform": body.platform})
    db.commit()
    return envelope({"runner_id": str(runner.id), "credential": raw, "workspace_id": str(tok.workspace_id)})


@router.post("/runners/pair-hosted")
def pair_hosted_worker(body: HostedPairBody, db: Session = Depends(get_db)) -> dict[str, Any]:
    secret = get_settings().runner_pairing_secret
    import hmac

    if not get_settings().hosted or not secret or not hmac.compare_digest(body.pairing_secret, secret):
        raise ApiError(401, "pairing_invalid", "Pairing failed", "Hosted worker pairing is not authorized.")
    raw = new_token("wth")
    runner = Runner(workspace_id=None, kind="hosted", name=body.name, platform=body.platform,
                    key_hash=token_hash(raw), last_seen_at=now())
    db.add(runner)
    db.flush()
    audit(db, workspace_id=None, actor="operator", action="runner.pair_hosted", resource_type="runner",
          resource_id=runner.id)
    db.commit()
    return envelope({"runner_id": str(runner.id), "credential": raw})


@router.post("/crew/pair")
def pair_crew(body: PairBody, db: Session = Depends(get_db)) -> dict[str, Any]:
    tok = _consume(db, body.pairing_token, "crew")
    raw = new_token("wtc")
    link = CrewLink(workspace_id=tok.workspace_id, key_hash=token_hash(raw), name=body.name)
    db.add(link)
    db.flush()
    audit(db, workspace_id=tok.workspace_id, actor="crew_app", action="crew.pair", resource_type="crew_link",
          resource_id=link.id)
    db.commit()
    return envelope({"crew_link_id": str(link.id), "credential": raw, "workspace_id": str(tok.workspace_id)})


def runner_fresh(r: Runner) -> bool:
    return bool(r.last_seen_at and (now() - r.last_seen_at).total_seconds() < HEARTBEAT_FRESH_SECONDS)


@router.get("/runners")
def list_runners(p: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    rows = db.scalars(select(Runner).where(Runner.workspace_id == p.workspace_id, Runner.revoked_at.is_(None))
                      .order_by(Runner.created_at.desc())).all()
    return envelope([{**runner_out(r), "connected": runner_fresh(r)} for r in rows])


@router.delete("/runners/{runner_id}")
def revoke_runner(runner_id: uuid.UUID, p: Principal = Depends(current_principal),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    runner = db.get(Runner, runner_id)
    if runner is None or runner.workspace_id != p.workspace_id:
        raise not_found("runner")
    runner.revoked_at = now()
    runner.status = "revoked"
    for job in db.scalars(select(Job).where(Job.lease_owner == runner.id, Job.status == "leased")):
        job.cancel_requested = True
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="runner.revoke", resource_type="runner",
          resource_id=runner.id)
    db.commit()
    return envelope({"revoked": True})


@router.get("/setup/status")
def setup_status(p: Principal = Depends(current_principal), db: Session = Depends(get_db)) -> dict[str, Any]:
    s = get_settings()
    if s.hosted and p.workspace.mode != "local":
        hosted = [r for r in db.scalars(select(Runner).where(Runner.kind == "hosted", Runner.revoked_at.is_(None)))
                  if runner_fresh(r)]
        worker = hosted[0] if hosted else None
        return envelope({"environment": "Hosted examples", "runner_connected": worker is not None,
                         "runner": runner_out(worker) if worker else None,
                         "kiro": (worker.capabilities.get("kiro") if worker else None),
                         "message": "Hosted worker connected." if worker else
                         "Live examples are temporarily unavailable. Try again or run locally."})
    rows = [r for r in db.scalars(select(Runner).where(Runner.workspace_id == p.workspace_id,
                                                       Runner.revoked_at.is_(None))) if runner_fresh(r)]
    runner = rows[0] if rows else None
    kiro = runner.capabilities.get("kiro") if runner else None
    if runner is None:
        message = "Runner not connected. Start the local runner and check again."
    elif not kiro or not kiro.get("binary"):
        message = "Kiro CLI was not found on the runner host. Install Kiro CLI, then restart the runner."
    elif not kiro.get("authenticated"):
        message = "Kiro is not authenticated. Sign in using Kiro, then retry."
    else:
        message = f"Runner connected. Kiro version: {kiro.get('version')}."
    ws: Workspace = p.workspace
    return envelope({"environment": "Local runner", "runner_connected": runner is not None,
                     "runner": runner_out(runner) if runner else None, "kiro": kiro, "message": message,
                     "workspace_id": str(ws.id)})
