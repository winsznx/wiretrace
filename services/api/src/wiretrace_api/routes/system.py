from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .. import __name__ as pkg
from ..core import now
from ..db import get_db
from ..errors import ApiError
from ..models import Runner
from ..settings import get_settings

router = APIRouter(tags=["system"])


@router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
def readyz(db: Session = Depends(get_db)) -> dict[str, object]:
    try:
        db.execute(text("select 1"))
    except Exception as exc:  # noqa: BLE001
        raise ApiError(503, "database_unavailable", "Service unavailable", "Database is not reachable.") from exc
    cutoff = now().timestamp() - 30
    runners = [r for r in db.scalars(select(Runner).where(Runner.revoked_at.is_(None)))
               if r.last_seen_at and r.last_seen_at.timestamp() > cutoff]
    return {"status": "ready", "database": "ok", "active_runners": len(runners)}


@router.get("/version")
def version() -> dict[str, str]:
    s = get_settings()
    return {"service": pkg.split(".")[0], "mode": s.wiretrace_mode, "commit": s.source_commit,
            "source_repo": s.source_repo}
