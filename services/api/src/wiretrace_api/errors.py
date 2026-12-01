"""application/problem+json errors and the response envelope."""

from __future__ import annotations

import uuid
from contextvars import ContextVar
from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

request_id_var: ContextVar[str] = ContextVar("request_id", default="")


def request_id() -> str:
    return request_id_var.get() or str(uuid.uuid4())


class ApiError(Exception):
    def __init__(self, status: int, code: str, title: str, detail: str = "",
                 field_errors: list[dict[str, str]] | None = None, headers: dict[str, str] | None = None) -> None:
        super().__init__(detail or title)
        self.status = status
        self.code = code
        self.title = title
        self.detail = detail
        self.field_errors = field_errors
        self.headers = headers or {}


def not_found(what: str = "resource") -> ApiError:
    return ApiError(404, "not_found", "Not found", f"This {what} could not be found.")


def conflict(detail: str, code: str = "conflict") -> ApiError:
    return ApiError(409, code, "Conflict", detail)


def forbidden(detail: str, code: str = "forbidden") -> ApiError:
    return ApiError(403, code, "Forbidden", detail)


def envelope(data: Any, **meta: Any) -> dict[str, Any]:
    return {"data": data, "meta": {"request_id": request_id(), **meta}}


def _problem(status: int, code: str, title: str, detail: str, field_errors: list[dict[str, str]] | None = None,
             headers: dict[str, str] | None = None) -> JSONResponse:
    body: dict[str, Any] = {
        "type": f"https://wiretrace.dev/problems/{code}",
        "title": title,
        "status": status,
        "detail": detail,
        "code": code,
        "request_id": request_id(),
    }
    if field_errors:
        body["field_errors"] = field_errors
    return JSONResponse(body, status_code=status, media_type="application/problem+json", headers=headers)


async def api_error_handler(_req: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)
    return _problem(exc.status, exc.code, exc.title, exc.detail, exc.field_errors, exc.headers)


async def validation_handler(_req: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    fields = [{"path": ".".join(str(p) for p in e["loc"] if p != "body"), "message": e["msg"]} for e in exc.errors()]
    return _problem(422, "validation_failed", "Validation failed", "One or more fields are invalid.", fields)


async def unhandled_handler(_req: Request, _exc: Exception) -> JSONResponse:
    return _problem(500, "internal_error", "Something went wrong",
                    f"Something went wrong. Retry or share reference {request_id()}.")
