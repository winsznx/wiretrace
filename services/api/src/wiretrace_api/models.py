"""PostgreSQL schema. Every tenant-owned row carries workspace_id; completed evidence is immutable."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSONB, list[Any]: JSONB, Any: JSONB}


def pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False)


def ws_fk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False,
                         index=True)


class Workspace(Base):
    __tablename__ = "workspaces"
    id: Mapped[uuid.UUID] = pk()
    mode: Mapped[str] = mapped_column(String(16))  # local | guest | judge
    name: Mapped[str] = mapped_column(String(120), default="Workspace")
    status: Mapped[str] = mapped_column(String(16), default="active")
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    retention_hours: Mapped[int] = mapped_column(Integer, default=720)
    created_at: Mapped[datetime] = created()
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Session(Base):
    __tablename__ = "sessions"
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = ws_fk()
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    principal: Mapped[str] = mapped_column(String(32))  # local_operator | guest | judge
    created_at: Mapped[datetime] = created()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PairingToken(Base):
    __tablename__ = "pairing_tokens"
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = ws_fk()
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    purpose: Mapped[str] = mapped_column(String(16), default="runner")  # runner | crew
    created_at: Mapped[datetime] = created()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Runner(Base):
    __tablename__ = "runners"
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16), default="local")  # local | hosted
    name: Mapped[str] = mapped_column(String(120))
    platform: Mapped[str] = mapped_column(String(120), default="")
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    capabilities: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    versions: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="active")
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created()
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CrewLink(Base):
    """A paired Kiro Crew app backend, scoped to one workspace."""

    __tablename__ = "crew_links"
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = ws_fk()
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(120), default="Kiro Crew")
    created_at: Mapped[datetime] = created()
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Server(Base):
    __tablename__ = "servers"
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = ws_fk()
    name: Mapped[str] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(Text, default="")
    origin: Mapped[str] = mapped_column(String(16), default="imported")  # imported | curated
    scenario_id: Mapped[str | None] = mapped_column(String(64))
    active_revision_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    created_at: Mapped[datetime] = created()
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (Index("ix_servers_ws_created", "workspace_id", "created_at"),)


class ServerRevision(Base):
    __tablename__ = "server_revisions"
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = ws_fk()
    server_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("servers.id", ondelete="CASCADE"))
    revision: Mapped[int] = mapped_column(Integer)
    config: Mapped[dict[str, Any]] = mapped_column(JSONB)  # secret values replaced by ${secret:NAME}
    config_hash: Mapped[str] = mapped_column(String(64))
    secret_refs: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    transport: Mapped[str] = mapped_column(String(8))
    optional_arg_groups: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    unsupported_fields: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    warnings: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    provenance: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = created()
    __table_args__ = (UniqueConstraint("server_id", "revision"),)


class Probe(Base):
    __tablename__ = "probes"
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = ws_fk()
    server_revision_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("server_revisions.id", ondelete="CASCADE"))
    spec: Mapped[dict[str, Any]] = mapped_column(JSONB)
    probe_hash: Mapped[str] = mapped_column(String(64))
    read_only_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = created()


class Investigation(Base):
    __tablename__ = "investigations"
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = ws_fk()
    probe_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("probes.id", ondelete="RESTRICT"))
    server_revision_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    state: Mapped[str] = mapped_column(String(32), default="awaiting_approval")
    outcome: Mapped[str | None] = mapped_column(String(32))
    version: Mapped[int] = mapped_column(Integer, default=1)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    origin: Mapped[str] = mapped_column(String(16), default="local")  # local | curated
    scenario_id: Mapped[str | None] = mapped_column(String(64))
    scenario_label: Mapped[str] = mapped_column(String(16), default="observed")
    budget: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    usage: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    scope_hash: Mapped[str] = mapped_column(String(64))
    execution_plan: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    context_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    first_divergence: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    failure_signature: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    baseline_stable: Mapped[bool | None] = mapped_column(Boolean)
    summary: Mapped[str] = mapped_column(Text, default="")
    reduction: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    reduced_config: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    crew_session_id: Mapped[str | None] = mapped_column(String(200))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (Index("ix_inv_ws_created", "workspace_id", "created_at"),)


class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = ws_fk()
    investigation_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    monitor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    repair_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    type: Mapped[str] = mapped_column(String(24))  # baseline | experiments | repair_test | repair_apply | monitor
    actor: Mapped[str] = mapped_column(String(64))
    scope_hash: Mapped[str] = mapped_column(String(64))
    precondition_hash: Mapped[str | None] = mapped_column(String(64))
    scope: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    decision: Mapped[str] = mapped_column(String(16))  # approved | rejected
    created_at: Mapped[datetime] = created()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Trial(Base):
    __tablename__ = "trials"
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = ws_fk()
    investigation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("investigations.id", ondelete="CASCADE"), index=True)
    experiment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    repair_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    phase: Mapped[str] = mapped_column(String(24))  # baseline | experiment | reduction | repair_original | ...
    pair_index: Mapped[int] = mapped_column(Integer)
    side: Mapped[str] = mapped_column(String(16))
    config_hash: Mapped[str] = mapped_column(String(64))
    probe_hash: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict[str, Any]] = mapped_column(JSONB)
    code: Mapped[str] = mapped_column(String(16))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    redaction: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created()


class TraceEventRow(Base):
    __tablename__ = "trace_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    workspace_id: Mapped[uuid.UUID] = ws_fk()
    trial_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("trials.id", ondelete="CASCADE"),
                                                index=True)
    seq: Mapped[int] = mapped_column(Integer)
    side: Mapped[str] = mapped_column(String(16))
    source: Mapped[str] = mapped_column(String(24))
    stage: Mapped[str] = mapped_column(String(24))
    direction: Mapped[str] = mapped_column(String(8))
    method: Mapped[str | None] = mapped_column(String(128))
    jsonrpc_id: Mapped[str | None] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(8))
    mono_ns: Mapped[int] = mapped_column(BigInteger)
    utc: Mapped[str] = mapped_column(String(40))
    bytes: Mapped[int] = mapped_column(Integer, default=0)
    truncated: Mapped[bool] = mapped_column(Boolean, default=False)
    observed: Mapped[bool] = mapped_column(Boolean, default=True)
    summary: Mapped[str] = mapped_column(Text, default="")
    payload: Mapped[Any] = mapped_column(JSONB, nullable=True)
    __table_args__ = (UniqueConstraint("trial_id", "seq"),)


class Experiment(Base):
    __tablename__ = "experiments"
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = ws_fk()
    investigation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("investigations.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # reduction | controlled
    hypothesis: Mapped[str] = mapped_column(Text, default="")
    hypothesis_status: Mapped[str] = mapped_column(String(16), default="proposed")
    mutation: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    label: Mapped[str] = mapped_column(Text, default="")
    candidate_hash: Mapped[str] = mapped_column(String(64))
    outcome: Mapped[str | None] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(Text, default="")
    cached: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(16), default="queued")
    proposed_by: Mapped[str] = mapped_column(String(32), default="engine")
    worker_task_id: Mapped[str | None] = mapped_column(String(200))
    evidence_ids: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    seq: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = created()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Repair(Base):
    __tablename__ = "repairs"
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = ws_fk()
    investigation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("investigations.id", ondelete="CASCADE"), index=True)
    original_hash: Mapped[str] = mapped_column(String(64))
    proposal: Mapped[dict[str, Any]] = mapped_column(JSONB)
    candidate_config: Mapped[dict[str, Any]] = mapped_column(JSONB)
    candidate_hash: Mapped[str] = mapped_column(String(64))
    diff: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(24), default="proposed")
    verification: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    apply_status: Mapped[str] = mapped_column(String(24), default="not_applied")
    apply_details: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    proposed_by: Mapped[str] = mapped_column(String(32), default="engine_rule")
    created_at: Mapped[datetime] = created()


class Artifact(Base):
    __tablename__ = "artifacts"
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = ws_fk()
    investigation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("investigations.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(24), default="reproduction_zip")
    status: Mapped[str] = mapped_column(String(16), default="preparing")
    object_key: Mapped[str | None] = mapped_column(String(300))
    size: Mapped[int] = mapped_column(BigInteger, default=0)
    sha256: Mapped[str | None] = mapped_column(String(64))
    manifest: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    report_md: Mapped[str | None] = mapped_column(Text)
    redaction: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Monitor(Base):
    __tablename__ = "monitors"
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = ws_fk()
    probe_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("probes.id", ondelete="CASCADE"))
    baseline_investigation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    name: Mapped[str] = mapped_column(String(120))
    expected: Mapped[dict[str, Any]] = mapped_column(JSONB)  # outcome + signature of the baseline
    schedule: Mapped[str] = mapped_column(String(64), default="daily")
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    scope_hash: Mapped[str] = mapped_column(String(64))
    native_bot_id: Mapped[str | None] = mapped_column(String(200))
    native_cron_name: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(16), default="active")  # active | paused | blocked | deleted
    status_reason: Mapped[str] = mapped_column(Text, default="")
    next_due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_outcome: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = created()


class MonitorRun(Base):
    __tablename__ = "monitor_runs"
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = ws_fk()
    monitor_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("monitors.id", ondelete="CASCADE"),
                                                  index=True)
    trigger_instance: Mapped[str] = mapped_column(String(200))
    triggered_by: Mapped[str] = mapped_column(String(32))  # operator | crew_bot | crew_cron
    investigation_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    status: Mapped[str] = mapped_column(String(16), default="queued")
    regression: Mapped[str | None] = mapped_column(String(24))  # unchanged | regressed | improved | unresolved
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = created()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (UniqueConstraint("monitor_id", "trigger_instance"),)


class RunEvent(Base):
    __tablename__ = "run_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    workspace_id: Mapped[uuid.UUID] = ws_fk()
    investigation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    type: Mapped[str] = mapped_column(String(32))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    state_version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = created()
    __table_args__ = (UniqueConstraint("investigation_id", "seq"),)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    workspace_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    actor: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64))
    resource_type: Mapped[str] = mapped_column(String(32))
    resource_id: Mapped[str | None] = mapped_column(String(64))
    outcome: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(Text, default="")
    meta: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    correlation_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = created()


class Job(Base):
    """Durable job queue with leases. Postgres is authoritative; runners claim over HTTP."""

    __tablename__ = "jobs"
    id: Mapped[uuid.UUID] = pk()
    workspace_id: Mapped[uuid.UUID] = ws_fk()
    investigation_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    kind: Mapped[str] = mapped_column(String(24))  # baseline | experiment | reduce | verify_repair | apply | ...
    target: Mapped[str] = mapped_column(String(16), default="local")  # local | hosted
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    dedupe_key: Mapped[str] = mapped_column(String(128), unique=True)
    status: Mapped[str] = mapped_column(String(16), default="queued")  # queued|leased|done|failed|cancelled|interrupted
    lease_owner: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created()
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (Index("ix_jobs_status_created", "status", "created_at"),)


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    scope: Mapped[str] = mapped_column(String(64))  # session or runner id
    route: Mapped[str] = mapped_column(String(200))
    key: Mapped[str] = mapped_column(String(200))
    body_hash: Mapped[str] = mapped_column(String(64))
    status_code: Mapped[int] = mapped_column(Integer)
    response: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created()
    __table_args__ = (UniqueConstraint("scope", "route", "key"),)
