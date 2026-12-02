"""Run one observed trial on one side and return normalized, redacted evidence."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import __version__
from .classify import SideFacts, classify
from .contracts import ProbeSpec, ServerConfig, Side, Trial, TrialCode, TrialResult
from .kiro import run_kiro
from .normalize import EventBuilder, observer_events, utc_now
from .redact import RedactionReport, Redactor
from .reference import run_reference, sdk_version
from .workspace import SecretResolutionError, TrialWorkspace, resolve_env


@dataclass
class TrialContext:
    """Everything a trial needs besides the server and probe."""

    secrets: dict[str, str] = field(default_factory=dict)
    kiro_binary: str | None = None
    kiro_version: str | None = None
    kiro_model: str | None = None
    base_dir: Path | None = None
    keep_workspace: bool = False


@dataclass
class TrialOutput:
    trial: Trial
    details: dict[str, Any]
    redaction: RedactionReport


async def run_trial(side: Side, server: ServerConfig, probe: ProbeSpec, ctx: TrialContext) -> TrialOutput:
    started_at = utc_now()
    t0 = time.monotonic()
    redactor = Redactor(ctx.secrets.values())
    report = RedactionReport()
    builder = EventBuilder(side, redactor, report)
    ws = TrialWorkspace.create(side, ctx.base_dir)
    versions: dict[str, str] = {"wiretrace_runner": __version__, "mcp_sdk": sdk_version()}
    details: dict[str, Any] = {}
    try:
        try:
            env = resolve_env(server.env, ctx.secrets)
        except SecretResolutionError as exc:
            result = TrialResult(trial_id=ws.trial_id, side=side, code=TrialCode.UNRESOLVED,
                                 reason=f"missing local secret values: {', '.join(exc.missing)}",
                                 failure_class="missing_prerequisite", completeness="partial", versions=versions)
            return _finish(ws, server, probe, result, builder, details, report, started_at)

        if side == "reference":
            facts, details = await run_reference(ws, server, probe, env)
        else:
            if not ctx.kiro_binary:
                result = TrialResult(trial_id=ws.trial_id, side=side, code=TrialCode.UNRESOLVED,
                                     reason="Kiro CLI is not available on this runner", failure_class="kiro_unavailable",
                                     completeness="partial", versions=versions)
                return _finish(ws, server, probe, result, builder, details, report, started_at)
            if ctx.kiro_version:
                versions["kiro_cli"] = ctx.kiro_version
            facts, details = await run_kiro(ws, server, probe, env, ctx.kiro_binary, ctx.kiro_model)
            _add_kiro_events(builder, details)
            if details.get("credits") is not None:
                facts.notes.append(f"Kiro reported {details['credits']} credits for this run")

        observer = observer_events(ws.read_observer_log(), builder)
        if side == "reference":
            builder.add(source="reference_sdk", stage="close", status="info",
                        summary=_reference_summary(facts, details))
        details = redactor.value(details, report)
        result = classify(ws.trial_id, side, probe, observer, facts, int((time.monotonic() - t0) * 1000), versions)
        return _finish(ws, server, probe, result, builder, details, report, started_at)
    finally:
        if not ctx.keep_workspace:
            ws.cleanup()


def _reference_summary(facts: SideFacts, details: dict[str, Any]) -> str:
    if facts.timed_out:
        return "reference client reached the trial deadline"
    if facts.client_error:
        return f"reference client error: {facts.client_error}"
    return f"reference client finished; negotiated protocol {details.get('protocol_version')}"


def _add_kiro_events(builder: EventBuilder, details: dict[str, Any]) -> None:
    for rec in details.get("stream_records", [])[:200]:
        rtype = str(rec.get("type", ""))
        if rtype in ("_unparsed",):
            continue
        update = (rec.get("data") or {}).get("update") or {}
        kind = update.get("sessionUpdate") if isinstance(update, dict) else None
        if kind in ("tool_call", "tool_call_update"):
            summary = f"Kiro {kind.replace('_', ' ')}: {update.get('title') or update.get('toolCallId')}"
            if update.get("status"):
                summary += f" ({update['status']})"
            builder.add(source="kiro_cli", stage="invoke", status="info", observed=True, summary=summary,
                        payload=builder.redactor.value(update, builder.report))
        elif rtype == "runError":
            builder.add(source="kiro_cli", stage="close", status="error", summary="Kiro run error",
                        payload=builder.redactor.value(rec.get("data"), builder.report))
        elif rtype == "runFinished":
            data = rec.get("data") or {}
            builder.add(source="kiro_cli", stage="close", status="info",
                        summary=f"Kiro run finished: {data.get('status')} ({data.get('stopReason')})")
        elif rtype == "sandboxStatus":
            builder.add(source="kiro_cli", stage="process_start", status="info", observed=True,
                        summary=f"Kiro sandbox {(rec.get('data') or {}).get('status')}")


def _finish(
    ws: TrialWorkspace,
    server: ServerConfig,
    probe: ProbeSpec,
    result: TrialResult,
    builder: EventBuilder,
    details: dict[str, Any],
    report: RedactionReport,
    started_at: str,
) -> TrialOutput:
    trial = Trial(
        result=result,
        events=builder.events,
        config_hash=server.fingerprint(),
        probe_hash=probe.fingerprint(),
        started_at=started_at,
        finished_at=datetime.now(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z"),
    )
    return TrialOutput(trial=trial, details=details, redaction=report)
