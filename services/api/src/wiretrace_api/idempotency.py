"""Idempotency-Key handling: same key and body replays the stored response; a different body is 409."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from wiretrace_runner.canonical import content_hash

from .auth import Principal
from .core import now
from .errors import conflict
from .models import IdempotencyKey

REPLAY_SECONDS = 24 * 3600


def idempotent(db: Session, p: Principal, request: Request, key: str | None, body: Any,
               run: Callable[[], tuple[int, dict[str, Any]]]) -> Any:
    if not key:
        status, payload = run()
        return JSONResponse(payload, status_code=status)
    if len(key) > 200:
        raise conflict("Idempotency-Key is too long.", "idempotency_key_invalid")
    scope = str(p.session.id)
    route = request.url.path
    body_hash = content_hash(body)
    existing = db.scalar(select(IdempotencyKey).where(IdempotencyKey.scope == scope, IdempotencyKey.route == route,
                                                      IdempotencyKey.key == key))
    if existing is not None and (now() - existing.created_at).total_seconds() < REPLAY_SECONDS:
        if existing.body_hash != body_hash:
            raise conflict("This Idempotency-Key was used with a different request body.", "idempotency_mismatch")
        return JSONResponse(existing.response, status_code=existing.status_code, headers={"Idempotent-Replay": "true"})
    status, payload = run()
    db.add(IdempotencyKey(scope=scope, route=route, key=key, body_hash=body_hash, status_code=status,
                          response=payload))
    db.commit()
    return JSONResponse(payload, status_code=status)
