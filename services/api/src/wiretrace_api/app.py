"""FastAPI application factory."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from .errors import ApiError, api_error_handler, request_id_var, unhandled_handler, validation_handler
from .routes import (
    artifacts,
    crew,
    examples,
    investigations,
    monitors,
    public,
    repairs,
    runner_internal,
    runners,
    servers,
    sessions,
    system,
    workspace,
)
from .settings import get_settings

log = logging.getLogger("wiretrace.api")


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    app = FastAPI(title="Wiretrace API", version="0.1.0", openapi_url="/api/v1/openapi.json", docs_url="/api/docs",
                  redoc_url=None)
    app.add_middleware(CORSMiddleware, allow_origins=settings.origins, allow_credentials=True,
                       allow_methods=["GET", "POST", "PATCH", "DELETE"],
                       allow_headers=["content-type", "x-csrf-token", "idempotency-key", "last-event-id",
                                      "authorization"])

    @app.middleware("http")
    async def context(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        rid = request.headers.get("x-request-id") or str(uuid.uuid4())
        token = request_id_var.set(rid[:64])
        started = time.monotonic()
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["x-request-id"] = rid[:64]
        response.headers["x-content-type-options"] = "nosniff"
        response.headers["referrer-policy"] = "no-referrer"
        quiet = request.url.path.startswith(("/api/v1/runner/", "/healthz")) and response.status_code < 400
        log.log(logging.DEBUG if quiet else logging.INFO, "%s %s %s %.1fms rid=%s", request.method, request.url.path,
                response.status_code, (time.monotonic() - started) * 1000, rid[:64])
        return response

    app.add_exception_handler(ApiError, api_error_handler)
    app.add_exception_handler(RequestValidationError, validation_handler)
    app.add_exception_handler(Exception, unhandled_handler)

    for module in (system, sessions, runners, servers, examples, investigations, repairs, artifacts, monitors,
                   workspace, crew, runner_internal, public):
        app.include_router(module.router, prefix="/api/v1")
    app.include_router(system.router)
    return app
