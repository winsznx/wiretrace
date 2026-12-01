"""Sessions, CSRF, origin checks, runner and Crew credentials.

Browser sessions use an opaque random cookie; only its SHA-256 is stored. Mutations require the
session's CSRF token in `X-CSRF-Token` and an allowed `Origin`. Runners and the Crew app use
bearer credentials issued through one-time pairing tokens.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .errors import ApiError
from .models import CrewLink, Runner, Workspace
from .models import Session as SessionRow
from .settings import get_settings

COOKIE = "wt_session"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def token_hash(token: str) -> str:
    key = get_settings().session_secret.encode()
    return hmac.new(key, token.encode(), hashlib.sha256).hexdigest()


def new_token(prefix: str) -> str:
    return f"{prefix}_{secrets.token_urlsafe(32)}"


@dataclass
class Principal:
    workspace: Workspace
    session: SessionRow
    actor: str

    @property
    def workspace_id(self) -> uuid.UUID:
        return self.workspace.id


def create_session(db: Session, workspace: Workspace, principal: str, ttl: timedelta) -> tuple[str, SessionRow]:
    raw = new_token("wts")
    row = SessionRow(workspace_id=workspace.id, token_hash=token_hash(raw), csrf_token=secrets.token_urlsafe(24),
                     principal=principal, expires_at=datetime.now(UTC) + ttl)
    db.add(row)
    return raw, row


def _check_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin is None:
        referer = request.headers.get("referer", "")
        origin = "/".join(referer.split("/")[:3]) if referer else None
    if origin is None:
        return  # non-browser clients (curl, tests) without Origin are subject to CSRF only
    if origin not in get_settings().origins:
        raise ApiError(403, "origin_rejected", "Forbidden", "Request origin is not allowed.")


def current_principal(request: Request, db: Session = Depends(get_db)) -> Principal:
    raw = request.cookies.get(COOKIE)
    if not raw:
        raise ApiError(401, "unauthenticated", "Sign in required", "Start a session to continue.")
    row = db.scalar(select(SessionRow).where(SessionRow.token_hash == token_hash(raw)))
    now = datetime.now(UTC)
    if row is None or row.revoked_at is not None or row.expires_at < now:
        raise ApiError(401, "session_expired", "Session expired", "Your session has expired. Start a new one.")
    workspace = db.get(Workspace, row.workspace_id)
    if workspace is None or workspace.status != "active" or (workspace.expires_at and workspace.expires_at < now):
        raise ApiError(401, "workspace_expired", "Workspace expired", "This workspace is no longer available.")
    if request.method not in SAFE_METHODS:
        _check_origin(request)
        supplied = request.headers.get("x-csrf-token", "")
        if not supplied or not hmac.compare_digest(supplied, row.csrf_token):
            raise ApiError(403, "csrf_failed", "Forbidden", "Missing or invalid CSRF token. Reload and retry.")
    return Principal(workspace=workspace, session=row, actor=row.principal)


def _bearer(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise ApiError(401, "unauthenticated", "Credential required", "A bearer credential is required.")
    return header.split(" ", 1)[1].strip()


def current_runner(request: Request, db: Session = Depends(get_db)) -> Runner:
    runner = db.scalar(select(Runner).where(Runner.key_hash == token_hash(_bearer(request))))
    if runner is None or runner.revoked_at is not None or runner.status != "active":
        raise ApiError(401, "runner_revoked", "Runner not authorized", "This runner credential is not valid.")
    runner.last_seen_at = datetime.now(UTC)
    db.commit()
    return runner


def current_crew(request: Request, db: Session = Depends(get_db)) -> CrewLink:
    link = db.scalar(select(CrewLink).where(CrewLink.key_hash == token_hash(_bearer(request))))
    if link is None or link.revoked_at is not None:
        raise ApiError(401, "crew_revoked", "Crew link not authorized", "Pair the Crew app with this workspace.")
    link.last_seen_at = datetime.now(UTC)
    db.commit()
    return link
