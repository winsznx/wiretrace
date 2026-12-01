"""Turn raw observer records into normalized, redacted trace events."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from .contracts import Side, TraceEvent
from .redact import RedactionReport, Redactor

METHOD_STAGE: dict[str, str] = {
    "initialize": "legacy_initialize",
    "notifications/initialized": "legacy_initialize",
    "server/discover": "discovery",
    "tools/list": "list",
    "prompts/list": "list",
    "resources/list": "list",
    "tools/call": "invoke",
    "prompts/get": "invoke",
    "resources/read": "invoke",
}

PAYLOAD_LIMIT = 16 * 1024


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _bounded(value: Any, redactor: Redactor, report: RedactionReport) -> Any:
    redacted = redactor.value(value, report)
    text = repr(redacted)
    if len(text) > PAYLOAD_LIMIT:
        return {"truncated_repr": text[:PAYLOAD_LIMIT]}
    return redacted


def _id_key(raw: Any) -> str | None:
    if raw is None:
        return None
    return str(raw)


class EventBuilder:
    def __init__(self, side: Side, redactor: Redactor, report: RedactionReport) -> None:
        self.side: Side = side
        self.redactor = redactor
        self.report = report
        self.events: list[TraceEvent] = []

    def add(self, **fields: Any) -> TraceEvent:
        fields.setdefault("utc", utc_now())
        fields.setdefault("side", self.side)
        if "summary" in fields:
            fields["summary"] = self.redactor.text(str(fields["summary"]), self.report)[:2000]
        event = TraceEvent(seq=len(self.events) + 1, **fields)
        self.events.append(event)
        return event


def observer_events(records: Iterable[dict[str, Any]], builder: EventBuilder) -> dict[str, Any]:
    """Append events for observer records. Returns facts the classifier needs."""
    pending: dict[str, str] = {}
    facts: dict[str, Any] = {
        "process_started": None,
        "exit_code": None,
        "first_s2c": False,
        "methods_c2s": [],
        "responses": {},
        "tool_calls": [],
        "stderr": [],
        "parse_errors": 0,
        "frames": 0,
    }
    for rec in records:
        kind = rec.get("kind")
        mono = int(rec.get("mono_ns", 0) or 0)
        utc = str(rec.get("utc") or utc_now())
        if kind == "process_start":
            ok = bool(rec.get("ok"))
            facts["process_started"] = ok
            builder.add(
                source="stdio_observer", stage="process_start", status="ok" if ok else "error",
                mono_ns=mono, utc=utc,
                summary=f"started {rec.get('argv0')}" if ok else f"could not start: {rec.get('error')}",
                payload={"cwd": rec.get("cwd"), "observer_version": rec.get("observer_version")},
            )
        elif kind == "frame":
            facts["frames"] += 1
            direction = str(rec.get("dir"))
            msg = rec.get("msg")
            size = int(rec.get("bytes", 0) or 0)
            truncated = bool(rec.get("truncated"))
            if not isinstance(msg, dict):
                facts["parse_errors"] += 1
                builder.add(
                    source="stdio_observer", stage="transport_ready", direction=direction, status="error",
                    mono_ns=mono, utc=utc, bytes=size, truncated=truncated,
                    summary=f"non-JSON-RPC output on {'stdout' if direction == 's2c' else 'stdin'}",
                    payload={"raw_excerpt": builder.redactor.text(str(rec.get("raw_excerpt", "")), builder.report)},
                )
                continue
            if direction == "s2c" and not facts["first_s2c"]:
                facts["first_s2c"] = True
                builder.add(source="derived", stage="transport_ready", direction="s2c", status="ok", mono_ns=mono,
                            utc=utc, observed=False, summary="first server frame received")
            method = msg.get("method")
            rid = _id_key(msg.get("id"))
            if method:
                stage = METHOD_STAGE.get(str(method), "capability")
                if direction == "c2s":
                    facts["methods_c2s"].append(method)
                    if rid is not None:
                        pending[f"c2s:{rid}"] = str(method)
                    if method == "tools/call":
                        params = msg.get("params") or {}
                        facts["tool_calls"].append(
                            {"name": params.get("name"), "arguments": params.get("arguments"), "id": rid}
                        )
                elif rid is not None:
                    pending[f"s2c:{rid}"] = str(method)
                builder.add(
                    source="stdio_observer", stage=stage, direction=direction, method=str(method), jsonrpc_id=rid,
                    status="info", mono_ns=mono, utc=utc, bytes=size, truncated=truncated,
                    summary=f"{'client' if direction == 'c2s' else 'server'} sent {method}",
                    payload=_bounded(msg.get("params"), builder.redactor, builder.report),
                )
            else:
                request_key = f"{'c2s' if direction == 's2c' else 's2c'}:{rid}"
                origin = pending.pop(request_key, None)
                stage = "response" if origin == "tools/call" else METHOD_STAGE.get(origin or "", "capability")
                is_error = "error" in msg
                result = msg.get("result")
                tool_error = isinstance(result, dict) and bool(result.get("isError"))
                if direction == "s2c" and origin:
                    facts["responses"][rid] = {"method": origin, "error": msg.get("error"), "result": result}
                status = "error" if (is_error or tool_error) else "ok"
                summary = f"response to {origin or 'unknown request'}"
                if is_error:
                    err = msg.get("error") or {}
                    summary += f": error {err.get('code')} {err.get('message')}"
                elif tool_error:
                    summary += ": tool returned isError"
                builder.add(
                    source="stdio_observer", stage=stage, direction=direction, method=origin, jsonrpc_id=rid,
                    status=status, mono_ns=mono, utc=utc, bytes=size, truncated=truncated, summary=summary,
                    payload=_bounded(msg.get("error") if is_error else result, builder.redactor, builder.report),
                )
        elif kind == "stderr":
            text = builder.redactor.text(str(rec.get("text", "")), builder.report)
            facts["stderr"].append(text)
            builder.add(source="server_log", stage="capability", status="info", mono_ns=mono, utc=utc,
                        summary=text.strip()[:500] or "(empty stderr chunk)")
        elif kind == "process_exit":
            facts["exit_code"] = rec.get("exit_code")
            builder.add(source="stdio_observer", stage="close", status="info", mono_ns=mono, utc=utc,
                        summary=f"server exited with code {rec.get('exit_code')}",
                        payload={"duration_ms": rec.get("duration_ms")})
        elif kind == "signal":
            builder.add(source="stdio_observer", stage="close", status="info", mono_ns=mono, utc=utc,
                        summary=f"observer received {rec.get('signal')}, terminating server")
        elif kind == "log_corrupt":
            builder.add(source="stdio_observer", stage="capability", status="error", mono_ns=mono, utc=utc,
                        observed=False, summary="observer log line could not be parsed")
    return facts
