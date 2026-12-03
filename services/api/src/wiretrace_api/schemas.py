"""Request bodies and response serializers (snake_case on the wire)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field
from wiretrace_runner.contracts import Expectation, ProtocolMode
from wiretrace_runner.repair import RepairEdit

from . import models as m


def iso(value: datetime | None) -> str | None:
    return value.isoformat().replace("+00:00", "Z") if value else None


# Requests --------------------------------------------------------------------------------------------------


class ValidateConfigBody(BaseModel):
    config_json: str = Field(max_length=256 * 1024)


class CreateServerBody(BaseModel):
    config_json: str = Field(max_length=256 * 1024)
    entry: str = Field(min_length=1, max_length=64)
    description: str = Field(default="", max_length=2000)
    optional_arg_groups: list[list[int]] = Field(default_factory=list, max_length=32)


class UpdateServerBody(BaseModel):
    expected_revision: int
    config_json: str | None = Field(default=None, max_length=256 * 1024)
    entry: str | None = None
    description: str | None = Field(default=None, max_length=2000)
    optional_arg_groups: list[list[int]] | None = None


class CreateProbeBody(BaseModel):
    server_id: uuid.UUID
    tool: str = Field(min_length=1, max_length=128)
    arguments: dict[str, Any] = Field(default_factory=dict)
    expected: Expectation = Field(default_factory=Expectation)
    protocol_mode: ProtocolMode = "auto"
    read_only_confirmed: bool


class CreateInvestigationBody(BaseModel):
    probe_id: uuid.UUID
    budget: dict[str, int] | None = None


class ApprovalBody(BaseModel):
    type: Literal["baseline", "experiments", "repair_test", "repair_apply"]
    scope_hash: str
    expected_version: int
    decision: Literal["approved", "rejected"]
    repair_id: uuid.UUID | None = None
    max_pairs: int | None = Field(default=None, ge=1, le=60)
    file_path: str | None = None
    file_hash: str | None = None


class StartBody(BaseModel):
    approval_id: uuid.UUID


class ExperimentBody(BaseModel):
    mutation_ids: list[str] = Field(min_length=1, max_length=10)
    set_values: dict[str, int] = Field(default_factory=dict)
    rationale: str = Field(min_length=1, max_length=2000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=50)
    approval_id: uuid.UUID


class ReduceBody(BaseModel):
    approval_id: uuid.UUID


class RepairBody(BaseModel):
    edits: list[RepairEdit] = Field(min_length=1, max_length=20)
    rationale: str = Field(min_length=1, max_length=2000)
    evidence_ids: list[str] = Field(default_factory=list, max_length=50)


class RepairActionBody(BaseModel):
    approval_id: uuid.UUID | None = None
    file_path: str | None = None
    reason: str = ""


class MonitorBody(BaseModel):
    baseline_investigation_id: uuid.UUID
    name: str = Field(min_length=1, max_length=120)
    schedule: str = Field(default="daily", pattern=r"^(daily|hourly|every_\d{2,5}s)$")
    timezone: str = Field(default="UTC", max_length=64)


class MonitorPatchBody(BaseModel):
    status: Literal["active", "paused"] | None = None
    native_bot_id: str | None = Field(default=None, max_length=200)
    native_cron_name: str | None = Field(default=None, max_length=200)
    schedule: str | None = Field(default=None, pattern=r"^(daily|hourly|every_\d{2,5}s)$")


class SettingsBody(BaseModel):
    retention_hours: int | None = Field(default=None, ge=1, le=24 * 365)
    default_max_pairs: int | None = Field(default=None, ge=1, le=60)
    default_trial_seconds: int | None = Field(default=None, ge=10, le=300)
    theme: Literal["dark", "light", "system"] | None = None


# Serializers ----------------------------------------------------------------------------------------------


def server_out(s: m.Server, rev: m.ServerRevision | None) -> dict[str, Any]:
    return {
        "id": str(s.id), "name": s.name, "description": s.description, "origin": s.origin,
        "scenario_id": s.scenario_id, "archived": s.archived_at is not None, "created_at": iso(s.created_at),
        "revision": revision_out(rev) if rev else None,
    }


def revision_out(r: m.ServerRevision) -> dict[str, Any]:
    return {
        "id": str(r.id), "revision": r.revision, "config": r.config, "config_hash": r.config_hash,
        "secret_refs": r.secret_refs, "transport": r.transport, "optional_arg_groups": r.optional_arg_groups,
        "unsupported_fields": r.unsupported_fields, "warnings": r.warnings, "created_at": iso(r.created_at),
    }


def probe_out(p: m.Probe) -> dict[str, Any]:
    return {"id": str(p.id), "server_revision_id": str(p.server_revision_id), "spec": p.spec,
            "probe_hash": p.probe_hash, "read_only_confirmed": p.read_only_confirmed, "created_at": iso(p.created_at)}


def investigation_out(i: m.Investigation, server_name: str | None = None) -> dict[str, Any]:
    return {
        "id": str(i.id), "state": i.state, "outcome": i.outcome, "version": i.version, "probe_id": str(i.probe_id),
        "server_revision_id": str(i.server_revision_id), "server_name": server_name,
        "parent_id": str(i.parent_id) if i.parent_id else None, "origin": i.origin, "scenario_id": i.scenario_id,
        "scenario_label": i.scenario_label, "budget": i.budget, "usage": i.usage, "scope_hash": i.scope_hash,
        "execution_plan": i.execution_plan, "first_divergence": i.first_divergence,
        "failure_signature": i.failure_signature, "baseline_stable": i.baseline_stable, "summary": i.summary,
        "reduction": i.reduction, "reduced_config": i.reduced_config, "crew_session_id": i.crew_session_id,
        "published_at": iso(i.published_at),
        "created_at": iso(i.created_at), "started_at": iso(i.started_at), "finished_at": iso(i.finished_at),
    }


def trial_out(t: m.Trial) -> dict[str, Any]:
    return {"id": str(t.id), "phase": t.phase, "pair_index": t.pair_index, "side": t.side, "code": t.code,
            "result": t.result, "config_hash": t.config_hash, "probe_hash": t.probe_hash,
            "experiment_id": str(t.experiment_id) if t.experiment_id else None,
            "repair_id": str(t.repair_id) if t.repair_id else None, "details": t.details,
            "redaction": t.redaction, "started_at": iso(t.started_at), "finished_at": iso(t.finished_at)}


def trace_out(e: m.TraceEventRow) -> dict[str, Any]:
    return {"id": e.id, "trial_id": str(e.trial_id), "seq": e.seq, "side": e.side, "source": e.source,
            "stage": e.stage, "direction": e.direction, "method": e.method, "jsonrpc_id": e.jsonrpc_id,
            "status": e.status, "mono_ns": e.mono_ns, "utc": e.utc, "bytes": e.bytes, "truncated": e.truncated,
            "observed": e.observed, "summary": e.summary, "payload": e.payload}


def experiment_out(x: m.Experiment) -> dict[str, Any]:
    return {"id": str(x.id), "investigation_id": str(x.investigation_id), "kind": x.kind, "hypothesis": x.hypothesis,
            "hypothesis_status": x.hypothesis_status, "mutation": x.mutation, "label": x.label,
            "candidate_hash": x.candidate_hash, "outcome": x.outcome, "reason": x.reason, "cached": x.cached,
            "status": x.status, "proposed_by": x.proposed_by, "worker_task_id": x.worker_task_id,
            "evidence_ids": x.evidence_ids, "seq": x.seq, "created_at": iso(x.created_at),
            "finished_at": iso(x.finished_at)}


def repair_out(r: m.Repair) -> dict[str, Any]:
    return {"id": str(r.id), "investigation_id": str(r.investigation_id), "original_hash": r.original_hash,
            "proposal": r.proposal, "candidate_config": r.candidate_config, "candidate_hash": r.candidate_hash,
            "diff": r.diff, "status": r.status, "verification": _verification_summary(r.verification),
            "apply_status": r.apply_status, "apply_details": r.apply_details, "proposed_by": r.proposed_by,
            "created_at": iso(r.created_at)}


def _verification_summary(v: dict[str, Any] | None) -> dict[str, Any] | None:
    if not v:
        return None
    return {k: v[k] for k in ("verified", "original_target_reproduced", "original_total", "repaired_both_passed",
                              "repaired_total", "summary") if k in v}


def artifact_out(a: m.Artifact) -> dict[str, Any]:
    return {"id": str(a.id), "investigation_id": str(a.investigation_id), "kind": a.kind, "status": a.status,
            "size": a.size, "sha256": a.sha256, "manifest": a.manifest, "report_md": a.report_md,
            "redaction": a.redaction, "error": a.error, "created_at": iso(a.created_at),
            "expires_at": iso(a.expires_at)}


def monitor_out(mo: m.Monitor) -> dict[str, Any]:
    return {"id": str(mo.id), "probe_id": str(mo.probe_id), "name": mo.name,
            "baseline_investigation_id": str(mo.baseline_investigation_id), "expected": mo.expected,
            "schedule": mo.schedule, "timezone": mo.timezone, "scope_hash": mo.scope_hash,
            "native_bot_id": mo.native_bot_id, "native_cron_name": mo.native_cron_name, "status": mo.status,
            "status_reason": mo.status_reason, "next_due_at": iso(mo.next_due_at),
            "last_run_at": iso(mo.last_run_at), "last_outcome": mo.last_outcome, "created_at": iso(mo.created_at)}


def monitor_run_out(r: m.MonitorRun) -> dict[str, Any]:
    return {"id": str(r.id), "monitor_id": str(r.monitor_id), "trigger_instance": r.trigger_instance,
            "triggered_by": r.triggered_by, "investigation_id": str(r.investigation_id) if r.investigation_id else None,
            "status": r.status, "regression": r.regression, "detail": r.detail, "created_at": iso(r.created_at),
            "finished_at": iso(r.finished_at)}


def runner_out(r: m.Runner) -> dict[str, Any]:
    return {"id": str(r.id), "kind": r.kind, "name": r.name, "platform": r.platform, "capabilities": r.capabilities,
            "versions": r.versions, "status": r.status, "last_seen_at": iso(r.last_seen_at),
            "created_at": iso(r.created_at)}
