from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from wiretrace_runner.contracts import ProbeSpec, ServerConfig
from wiretrace_runner.importer import parse_mcp_json
from wiretrace_runner.reduce import extract_atoms
from wiretrace_runner.secrets import save_local_secrets

from ..auth import Principal, current_principal
from ..core import ACTIVE, audit, now
from ..db import get_db
from ..errors import ApiError, conflict, envelope
from ..models import Investigation, Probe, Server, ServerRevision
from ..schemas import (
    CreateProbeBody,
    CreateServerBody,
    UpdateServerBody,
    ValidateConfigBody,
    probe_out,
    server_out,
)
from ..service import owned
from ..settings import get_settings

router = APIRouter(tags=["servers"])


def _hosted_guard(p: Principal) -> None:
    if get_settings().hosted and p.workspace.mode != "local":
        raise ApiError(403, "curated_only", "Forbidden",
                       "The hosted app runs approved examples only. Run Wiretrace locally to test your own servers.")


@router.post("/configs/validate")
def validate_config(body: ValidateConfigBody, p: Principal = Depends(current_principal)) -> dict[str, Any]:
    _hosted_guard(p)
    parsed = parse_mcp_json(body.config_json)
    return envelope({"entries": [e.public() for e in parsed.entries], "errors": parsed.errors,
                     "executed": False})


def _new_revision(db: Session, p: Principal, server: Server, config_json: str, entry_name: str,
                  optional_arg_groups: list[list[int]], revision: int) -> ServerRevision:
    parsed = parse_mcp_json(config_json)
    if parsed.errors:
        raise ApiError(422, "invalid_config", "Configuration invalid", parsed.errors[0]["message"],
                       field_errors=parsed.errors)
    entry = next((e for e in parsed.entries if e.name == entry_name), None)
    if entry is None:
        raise ApiError(422, "entry_missing", "Choose an MCP server entry.",
                       f"No entry named {entry_name!r}.", field_errors=[{"path": "entry", "message": "not found"}])
    if entry.config is None:
        raise ApiError(422, "invalid_entry", "Configuration invalid", "The selected entry is not valid.",
                       field_errors=entry.errors)
    config: ServerConfig = entry.config
    try:
        extract_atoms(config, optional_arg_groups)
    except ValueError as exc:
        raise ApiError(422, "invalid_arg_groups", "Configuration invalid", str(exc)) from exc
    if entry.extracted_secrets:
        save_local_secrets(entry.extracted_secrets)
    rev = ServerRevision(workspace_id=p.workspace_id, server_id=server.id, revision=revision,
                         config=config.model_dump(mode="json"), config_hash=config.fingerprint(),
                         secret_refs=config.secret_refs(), transport=config.transport,
                         optional_arg_groups=optional_arg_groups, unsupported_fields=entry.unsupported_fields,
                         warnings=entry.warnings, provenance={"source": "import", "entry": entry_name})
    db.add(rev)
    db.flush()
    server.active_revision_id = rev.id
    return rev


@router.post("/servers", status_code=201)
def create_server(body: CreateServerBody, p: Principal = Depends(current_principal),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    _hosted_guard(p)
    server = Server(workspace_id=p.workspace_id, name=body.entry, description=body.description)
    db.add(server)
    db.flush()
    rev = _new_revision(db, p, server, body.config_json, body.entry, body.optional_arg_groups, 1)
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="server.create", resource_type="server",
          resource_id=server.id, meta={"config_hash": rev.config_hash})
    db.commit()
    return envelope({**server_out(server, rev), "message": "Server configuration saved. Nothing has been executed."})


@router.get("/servers")
def list_servers(p: Principal = Depends(current_principal), db: Session = Depends(get_db),
                 q: str | None = Query(default=None, max_length=100), transport: str | None = None,
                 include_archived: bool = False, limit: int = Query(default=50, le=100),
                 cursor: str | None = None) -> dict[str, Any]:
    stmt = select(Server).where(Server.workspace_id == p.workspace_id)
    if not include_archived:
        stmt = stmt.where(Server.archived_at.is_(None))
    if q:
        stmt = stmt.where(or_(Server.name.ilike(f"%{q}%"), Server.description.ilike(f"%{q}%")))
    if cursor:
        stmt = stmt.where(Server.created_at < cursor)
    rows = db.scalars(stmt.order_by(Server.created_at.desc()).limit(limit + 1)).all()
    out = []
    for s in rows[:limit]:
        rev = db.get(ServerRevision, s.active_revision_id) if s.active_revision_id else None
        if transport and (rev is None or rev.transport != transport):
            continue
        out.append(server_out(s, rev))
    next_cursor = rows[limit - 1].created_at.isoformat() if len(rows) > limit else None
    return envelope(out, next_cursor=next_cursor)


@router.get("/servers/{server_id}")
def get_server(server_id: uuid.UUID, p: Principal = Depends(current_principal),
               db: Session = Depends(get_db)) -> dict[str, Any]:
    s = owned(db, Server, server_id, p.workspace_id, "server")
    rev = db.get(ServerRevision, s.active_revision_id) if s.active_revision_id else None
    revisions = db.scalars(select(ServerRevision).where(ServerRevision.server_id == s.id)
                           .order_by(ServerRevision.revision.desc())).all()
    probes = db.scalars(select(Probe).where(Probe.server_revision_id.in_([r.id for r in revisions]))
                        .order_by(Probe.created_at.desc())).all()
    tools: list[str] = []
    atoms = []
    if rev:
        atoms = [a.model_dump() for a in extract_atoms(ServerConfig.model_validate(rev.config),
                                                        rev.optional_arg_groups)]
    return envelope({**server_out(s, rev), "revisions": [{"id": str(r.id), "revision": r.revision,
                                                          "config_hash": r.config_hash} for r in revisions],
                     "probes": [probe_out(x) for x in probes], "atoms": atoms, "known_tools": tools})


@router.patch("/servers/{server_id}")
def update_server(server_id: uuid.UUID, body: UpdateServerBody, p: Principal = Depends(current_principal),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    _hosted_guard(p)
    s = owned(db, Server, server_id, p.workspace_id, "server")
    current = db.get(ServerRevision, s.active_revision_id) if s.active_revision_id else None
    current_no = current.revision if current else 0
    if body.expected_revision != current_no:
        raise conflict("This server changed since you opened it. Reload to see the latest revision.",
                       "version_conflict")
    if body.description is not None:
        s.description = body.description
    rev = current
    if body.config_json is not None:
        rev = _new_revision(db, p, s, body.config_json, body.entry or s.name,
                            body.optional_arg_groups if body.optional_arg_groups is not None
                            else (current.optional_arg_groups if current else []), current_no + 1)
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="server.update", resource_type="server",
          resource_id=s.id)
    db.commit()
    return envelope({**server_out(s, rev), "message": "Server configuration saved. Nothing has been executed."})


@router.post("/servers/{server_id}/duplicate", status_code=201)
def duplicate_server(server_id: uuid.UUID, p: Principal = Depends(current_principal),
                     db: Session = Depends(get_db)) -> dict[str, Any]:
    _hosted_guard(p)
    s = owned(db, Server, server_id, p.workspace_id, "server")
    rev = db.get(ServerRevision, s.active_revision_id)
    if rev is None:
        raise conflict("This server has no configuration to duplicate.")
    copy = Server(workspace_id=p.workspace_id, name=s.name, description=f"Copy of {s.name}. {s.description}"[:2000])
    db.add(copy)
    db.flush()
    new_rev = ServerRevision(workspace_id=p.workspace_id, server_id=copy.id, revision=1, config=rev.config,
                             config_hash=rev.config_hash, secret_refs=rev.secret_refs, transport=rev.transport,
                             optional_arg_groups=rev.optional_arg_groups, unsupported_fields=rev.unsupported_fields,
                             warnings=rev.warnings, provenance={"source": "duplicate", "from": str(rev.id)})
    db.add(new_rev)
    db.flush()
    copy.active_revision_id = new_rev.id
    db.commit()
    return envelope(server_out(copy, new_rev))


def _active_runs(db: Session, server: Server) -> int:
    rev_ids = select(ServerRevision.id).where(ServerRevision.server_id == server.id)
    return db.scalar(select(func.count()).select_from(Investigation).where(
        Investigation.server_revision_id.in_(rev_ids), Investigation.state.in_(ACTIVE))) or 0


@router.post("/servers/{server_id}/archive")
def archive_server(server_id: uuid.UUID, p: Principal = Depends(current_principal),
                   db: Session = Depends(get_db)) -> dict[str, Any]:
    s = owned(db, Server, server_id, p.workspace_id, "server")
    if _active_runs(db, s):
        raise conflict("This server has active investigations. Cancel them before archiving.")
    s.archived_at = None if s.archived_at else now()
    db.commit()
    return envelope({"archived": s.archived_at is not None})


@router.delete("/servers/{server_id}")
def delete_server(server_id: uuid.UUID, p: Principal = Depends(current_principal),
                  db: Session = Depends(get_db)) -> dict[str, Any]:
    s = owned(db, Server, server_id, p.workspace_id, "server")
    if _active_runs(db, s):
        raise conflict("This server has active investigations. Cancel them before deleting.")
    rev_ids = [r for r in db.scalars(select(ServerRevision.id).where(ServerRevision.server_id == s.id))]
    has_runs = db.scalar(select(func.count()).select_from(Investigation)
                         .where(Investigation.server_revision_id.in_(rev_ids))) or 0
    if has_runs:
        raise conflict(f"{has_runs} investigations reference this server. Archive it instead, or delete those "
                       "investigations first.", "has_investigations")
    db.delete(s)
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="server.delete", resource_type="server",
          resource_id=server_id)
    db.commit()
    return envelope({"deleted": True})


@router.post("/probes", status_code=201)
def create_probe(body: CreateProbeBody, p: Principal = Depends(current_principal),
                 db: Session = Depends(get_db)) -> dict[str, Any]:
    _hosted_guard(p)
    s = owned(db, Server, body.server_id, p.workspace_id, "server")
    if not body.read_only_confirmed:
        raise ApiError(422, "read_only_required", "Confirmation required",
                       "Confirm that this tool call is read-only. Tool annotations alone are not proof.",
                       field_errors=[{"path": "read_only_confirmed", "message": "must be confirmed"}])
    spec = ProbeSpec(tool=body.tool, arguments=body.arguments, expected=body.expected,
                     protocol_mode=body.protocol_mode)
    probe = Probe(workspace_id=p.workspace_id, server_revision_id=s.active_revision_id, spec=spec.model_dump(),
                  probe_hash=spec.fingerprint(), read_only_confirmed=True)
    db.add(probe)
    db.commit()
    return envelope(probe_out(probe))


@router.get("/probes")
def list_probes(p: Principal = Depends(current_principal), db: Session = Depends(get_db),
                limit: int = Query(default=50, le=100)) -> dict[str, Any]:
    rows = db.scalars(select(Probe).where(Probe.workspace_id == p.workspace_id)
                      .order_by(Probe.created_at.desc()).limit(limit)).all()
    return envelope([probe_out(x) for x in rows])


@router.get("/probes/{probe_id}")
def get_probe(probe_id: uuid.UUID, p: Principal = Depends(current_principal),
              db: Session = Depends(get_db)) -> dict[str, Any]:
    return envelope(probe_out(owned(db, Probe, probe_id, p.workspace_id, "probe")))
