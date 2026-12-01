from __future__ import annotations

from datetime import timedelta
from ipaddress import ip_address

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import COOKIE, Principal, create_session, current_principal
from ..core import audit, now
from ..db import get_db
from ..errors import ApiError, envelope
from ..models import Workspace
from ..ratelimit import limit
from ..settings import get_settings

router = APIRouter(tags=["sessions"])


def _set_cookie(response: Response, raw: str, ttl: timedelta) -> None:
    response.set_cookie(COOKIE, raw, max_age=int(ttl.total_seconds()), httponly=True,
                        secure=get_settings().secure_cookies, samesite="lax", path="/")


def _session_payload(p_csrf: str, ws: Workspace, principal: str) -> dict[str, object]:
    s = get_settings()
    return {"workspace": {"id": str(ws.id), "mode": ws.mode, "name": ws.name,
                          "expires_at": ws.expires_at.isoformat() if ws.expires_at else None},
            "principal": principal, "csrf_token": p_csrf, "environment": "Local runner" if not s.hosted
            else "Hosted examples", "mode": s.wiretrace_mode}


def _is_loopback(request: Request) -> bool:
    host = request.client.host if request.client else ""
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return host in ("localhost", "testclient")


@router.post("/sessions/local")
def local_session(request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, object]:
    s = get_settings()
    if s.hosted:
        raise ApiError(403, "local_only", "Forbidden", "Local sessions are only available in local mode.")
    if not _is_loopback(request):
        raise ApiError(403, "loopback_only", "Forbidden", "Local sessions are only issued to loopback clients.")
    ws = db.scalar(select(Workspace).where(Workspace.mode == "local", Workspace.status == "active"))
    if ws is None:
        ws = Workspace(mode="local", name="Local workspace", retention_hours=s.wiretrace_retention_hours)
        db.add(ws)
        db.flush()
    ttl = timedelta(days=7)
    raw, row = create_session(db, ws, "local_operator", ttl)
    audit(db, workspace_id=ws.id, actor="local_operator", action="session.create", resource_type="session")
    db.commit()
    _set_cookie(response, raw, ttl)
    return envelope(_session_payload(row.csrf_token, ws, "local_operator"))


@router.post("/sessions/guest")
def guest_session(request: Request, response: Response, db: Session = Depends(get_db)) -> dict[str, object]:
    s = get_settings()
    if not s.hosted:
        raise ApiError(403, "hosted_only", "Forbidden", "Guest sessions are only available on the hosted app.")
    limit(f"guest:{request.client.host if request.client else 'unknown'}", 10, 3600)
    ttl = timedelta(hours=s.wiretrace_guest_retention_hours)
    ws = Workspace(mode="guest", name="Guest workspace", retention_hours=s.wiretrace_guest_retention_hours,
                   expires_at=now() + ttl)
    db.add(ws)
    db.flush()
    raw, row = create_session(db, ws, "guest", ttl)
    audit(db, workspace_id=ws.id, actor="guest", action="session.create", resource_type="session")
    db.commit()
    _set_cookie(response, raw, ttl)
    return envelope(_session_payload(row.csrf_token, ws, "guest"))


@router.get("/session")
def get_session(request: Request, db: Session = Depends(get_db)) -> dict[str, object]:
    """Returns the current session, or null data when there is none (so the app can start one)."""
    if not request.cookies.get(COOKIE):
        return envelope(None)
    try:
        p = current_principal(request, db)
    except ApiError as exc:
        if exc.status == 401:
            return envelope(None)
        raise
    return envelope(_session_payload(p.session.csrf_token, p.workspace, p.actor))


@router.delete("/session")
def delete_session(response: Response, p: Principal = Depends(current_principal),
                   db: Session = Depends(get_db)) -> dict[str, object]:
    row = db.merge(p.session)
    row.revoked_at = now()
    audit(db, workspace_id=p.workspace_id, actor=p.actor, action="session.revoke", resource_type="session")
    db.commit()
    response.delete_cookie(COOKIE, path="/")
    return envelope({"revoked": True})
