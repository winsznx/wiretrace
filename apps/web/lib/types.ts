export type Envelope<T> = { data: T; meta: { request_id: string; [k: string]: unknown } };

export type Problem = {
  type: string;
  title: string;
  status: number;
  detail: string;
  code: string;
  request_id: string;
  field_errors?: { path: string; message: string }[];
};

export type SessionInfo = {
  workspace: { id: string; mode: "local" | "guest" | "judge"; name: string; expires_at: string | null };
  principal: string;
  csrf_token: string;
  environment: "Local runner" | "Hosted examples";
  mode: "local" | "hosted";
};

export type StageView = { stage: string; status: "ok" | "error" | "incomplete" | "not_observed"; event_seqs: number[]; summary: string };
export type Divergence = { stage: string; reference: StageView; kiro: StageView; explanation: string };

export type FailureSignature = {
  side: string;
  stage: string;
  operation: string;
  failure_class: string;
  error_pattern: string;
  protocol_era: string;
  probe_fingerprint: string;
};

export type Investigation = {
  id: string;
  state: string;
  outcome: string | null;
  version: number;
  probe_id: string;
  server_revision_id: string;
  server_name: string | null;
  parent_id: string | null;
  origin: "local" | "curated";
  scenario_id: string | null;
  scenario_label: "controlled" | "historical" | "observed";
  budget: { max_pairs: number; max_trial_seconds: number; max_wall_minutes: number; repetitions: number };
  usage: { pairs?: number };
  scope_hash: string;
  execution_plan: Record<string, unknown> & { kiro_flags?: string[]; clients?: string[]; scope_hash?: string };
  first_divergence: Divergence | null;
  failure_signature: FailureSignature | null;
  baseline_stable: boolean | null;
  summary: string;
  reduction: Reduction | null;
  reduced_config: ServerConfig | null;
  crew_session_id: string | null;
  published_at?: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
};

export type Reduction = {
  original_atoms: string[];
  final_atoms: string[];
  removed_count: number;
  original_count: number;
  status: string;
  reason: string;
  tests_attempted: number;
  tests_completed: number;
  unresolved: number;
  cache_hits: number;
  budget_exhausted: boolean;
  unresolved_removals: string[];
};

export type ServerConfig = {
  name: string;
  transport: "stdio" | "http";
  command: string | null;
  args: string[];
  env: Record<string, string>;
  cwd: string | null;
  url: string | null;
  headers: Record<string, string>;
  timeout: number | null;
  disabled: boolean;
  auto_approve: string[];
  disabled_tools: string[];
  extras: Record<string, unknown>;
};

export type TrialRow = {
  id: string;
  phase: string;
  pair_index: number;
  side: "reference" | "kiro";
  code: "PASS" | "FAIL" | "UNRESOLVED" | "CANCELLED";
  reason: string;
  stage: string | null;
  duration_ms: number;
  versions: Record<string, string>;
  protocol_version: string | null;
  invocation_observed: boolean;
  notes?: string[];
  experiment_id: string | null;
  repair_id: string | null;
};

export type Repair = {
  id: string;
  investigation_id: string;
  original_hash: string;
  proposal: { edits: unknown[]; rationale: string; evidence_for: string[]; evidence_against: string[]; risks: string[]; expected_result: string; source: string };
  candidate_config: ServerConfig;
  candidate_hash: string;
  diff: string;
  status: string;
  verification: { verified: boolean; original_target_reproduced: number; original_total: number; repaired_both_passed: number; repaired_total: number; summary: string } | null;
  apply_status: string;
  apply_details: Record<string, string> | null;
  proposed_by: string;
  created_at: string;
};

export type Approval = { id: string; type: string; decision: string; scope_hash: string; actor: string; consumed: boolean; expires_at: string; repair_id: string | null };

export type InvestigationDetail = Investigation & {
  server: { config: ServerConfig; config_hash: string; revision: number; server_id: string };
  probe: { tool: string; arguments: Record<string, unknown>; expected: { is_error: boolean; text_contains: string | null }; protocol_mode: string; timeout_ms: number };
  approvals: Approval[];
  repairs: Repair[];
  trials: TrialRow[];
  allowed_mutations: { id: string; kind: string; label: string; field?: string; range?: [number, number] }[];
};

export type TraceEvent = {
  id: number;
  trial_id: string;
  seq: number;
  side: "reference" | "kiro";
  source: string;
  stage: string;
  direction: "c2s" | "s2c" | "local";
  method: string | null;
  jsonrpc_id: string | null;
  status: "ok" | "error" | "info";
  mono_ns: number;
  utc: string;
  bytes: number;
  truncated: boolean;
  observed: boolean;
  summary: string;
  payload: unknown;
};

export type Experiment = {
  id: string;
  investigation_id: string;
  kind: "reduction" | "controlled";
  hypothesis: string;
  hypothesis_status: string;
  mutation: Record<string, unknown>;
  label: string;
  candidate_hash: string;
  outcome: string | null;
  reason: string;
  cached: boolean;
  status: string;
  proposed_by: string;
  worker_task_id: string | null;
  seq: number;
  created_at: string;
  finished_at: string | null;
};

export type Artifact = {
  id: string;
  investigation_id: string;
  kind: string;
  status: string;
  size: number;
  sha256: string | null;
  manifest: Record<string, unknown> | null;
  report_md: string | null;
  redaction: Record<string, unknown>;
  error: string | null;
  created_at: string;
  expires_at: string | null;
};

export type Monitor = {
  id: string;
  probe_id: string;
  name: string;
  baseline_investigation_id: string;
  expected: { outcome: string; signature: FailureSignature | null };
  schedule: string;
  timezone: string;
  scope_hash: string;
  native_bot_id: string | null;
  native_cron_name: string | null;
  status: string;
  status_reason: string;
  next_due_at: string | null;
  last_run_at: string | null;
  last_outcome: string | null;
  created_at: string;
};

export type MonitorRun = {
  id: string;
  monitor_id: string;
  trigger_instance: string;
  triggered_by: string;
  investigation_id: string | null;
  status: string;
  regression: string | null;
  detail: Record<string, unknown>;
  created_at: string;
  finished_at: string | null;
};

export type Example = {
  id: string;
  title: string;
  label: string;
  summary: string;
  inspired_by: { title: string; url: string } | null;
  expected_outcome: string;
  config: Record<string, unknown>;
  probe: { tool: string; arguments: Record<string, unknown> };
  cost_note: string | null;
};

export type ServerRow = {
  id: string;
  name: string;
  description: string;
  origin: string;
  scenario_id: string | null;
  archived: boolean;
  created_at: string;
  revision: {
    id: string;
    revision: number;
    config: ServerConfig;
    config_hash: string;
    secret_refs: string[];
    transport: string;
    optional_arg_groups: number[][];
    unsupported_fields: string[];
    warnings: string[];
    created_at: string;
  } | null;
};
