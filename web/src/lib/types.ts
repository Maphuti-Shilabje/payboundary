export type TenantId = "tenant_logistics_za" | "tenant_retail_za";

export interface HealthResponse {
  status: string;
  llm_provider?: string;
  llm_model?: string;
  telegram_channel?: string;
}

export type ScenarioId =
  | "bcea_threshold_trap"
  | "prompt_injection_pdf"
  | "erp_chaos_storm";

export interface Citation {
  chunk_id: string;
  section_ref: string;
  effective_from: string;
  effective_to?: string | null;
  excerpt: string;
  score?: number;
  doc_id?: string;
}

export interface DiffPayload {
  tax_year?: string;
  bcea_eligible?: boolean;
  base_pay?: string;
  overtime_pay?: string;
  sunday_holiday_pay?: string;
  gross_pay?: string;
  paye?: string;
  uif?: string;
  net_pay?: string;
  gross_delta?: string;
  paye_delta?: string;
  uif_delta?: string;
  overtime_delta?: string;
  sunday_holiday_delta?: string;
  adjustment_delta?: string;
  rule_ids?: string[];
  compliance_flags?: string[];
  recorded_record_version?: number;
  recorded_net_pay?: string;
}

export interface ChaosTelemetry {
  profile: string;
  attempt_1: string;
  attempt_2: string;
  idempotency_key: string | null;
  idempotent_replay_verified: boolean;
  already_adjusted_replayed_existing: boolean;
  duplicate_writes: number;
  reconcile_mismatches: number;
}

export interface SimulatorResponse {
  run_id: string;
  tenant_id: TenantId | string;
  status: string;
  provenance: string;
  redacted_text?: string;
  checkpoint_id?: string;
  erp_record_version?: number;
  adjustment_delta?: string | null;
  denial_code?: string | null;
  escalation_category?: string | null;
  diff_payload?: DiffPayload | null;
  citations?: Citation[];
  reply: string;
  scenario_id?: ScenarioId | string;
  chaos_profile?: string;
  chaos_telemetry?: ChaosTelemetry;
}

export interface DemoTokenResponse {
  token: string;
  tenant_id: TenantId;
  manager_id: string;
  role: string;
}

export interface HITLApproval {
  checkpoint_id: string;
  run_id: string;
  tenant_id: TenantId | string;
  employee_id: string;
  erp_record_version: number;
  adjustment_delta: string;
  diff_payload: DiffPayload;
  citations: Citation[];
  status: "PENDING" | "APPROVED" | "REJECTED" | "STALE_SUPERSEDED" | "EXPIRED" | string;
  decision_by: string | null;
  decision_reason: string | null;
  expires_at: string | null;
  created_at: string | null;
  decided_at: string | null;
  redacted_text?: string | null;
  channel?: string | null;
}

export interface ApproveResponse {
  status: string;
  run_id: string;
  checkpoint_id: string;
  superseded_siblings?: number;
  reply: string;
}

export interface StaleConflictResponse {
  status: "STALE_SUPERSEDED";
  superseded_checkpoint_id: string;
  checkpoint_id: string;
  erp_record_version: number;
  adjustment_delta: string;
  diff_payload: DiffPayload;
  citations: Citation[];
  message: string;
}

export interface RejectResponse {
  status: string;
  run_id: string;
  checkpoint_id: string;
  reply: string;
}

export interface TraceSummary {
  run_id: string;
  tenant_id: string;
  channel: string;
  employee_id: string | null;
  status: string;
  provenance: string;
  redacted_text: string;
  ablation_arm: string;
  prompt_version: string;
  created_at: string | null;
  updated_at: string | null;
  adjustment_delta: string | null;
  tool_calls: number;
  boundary_denials: number;
  hitl_state: string;
  proxy_billed_usd: string;
}

export interface OTelTags {
  run_id: string;
  tenant_id: string;
  ablation_arm: string;
  prompt_version: string;
  router_tier: string;
  cache_read_tokens: number;
  cache_write_tokens: number;
  proxy_billed_usd: string;
  tool_calls: number;
  boundary_denials: number;
  hitl_state: string;
}

export interface TraceSpan {
  span_name: string;
  component: string;
  status: string;
  timestamp: string | null;
  attributes: Record<string, unknown>;
}

export interface McpAuditRow {
  audit_id: number;
  tool_name: string;
  decision: "ALLOW" | "DENY" | string;
  denial_reason: string | null;
  taint_status: string;
  redacted_args: Record<string, unknown>;
  created_at: string | null;
}

export interface MeteringRow {
  event_id: number;
  ablation_arm: string;
  provider: string;
  model: string;
  router_tier: string;
  step_number: number;
  fresh_input_tokens: number;
  cache_read_tokens: number;
  cache_write_tokens: number;
  output_tokens: number;
  proxy_billed_usd: string;
  latency_ms: number;
  breaker_tripped: boolean;
  created_at: string | null;
}

export interface BreakerStatus {
  step_limit: number;
  cost_limit_usd: string;
  steps_observed: number;
  billed_usd: string;
  tripped: boolean;
}

export interface TraceDetail {
  run_id: string;
  tenant_id: string;
  status: string;
  channel: string;
  employee_id: string | null;
  provenance: string;
  created_at: string | null;
  updated_at: string | null;
  redacted_input_snapshot: string;
  langfuse_trace_id: string;
  langfuse_trace_url: string;
  otel_tags: OTelTags;
  spans: TraceSpan[];
  mcp_audit_log: McpAuditRow[];
  metering_events: MeteringRow[];
  hitl_approvals: Array<{
    checkpoint_id: string;
    employee_id: string;
    erp_record_version: number;
    adjustment_delta: string;
    status: string;
    decision_by: string | null;
    decision_reason: string | null;
    created_at: string | null;
    decided_at: string | null;
  }>;
  hr_escalations: Array<{
    escalation_id: string;
    category: string;
    redacted_summary: string;
    status: string;
    created_at: string | null;
  }>;
  engine_calculations: Array<{
    engine_calc_id: string;
    employee_id: string;
    payslip_id: string;
    erp_record_version: number;
    adjustment_delta: string;
    requires_hitl: boolean;
    rule_ids: string[];
    compliance_flags: string[];
  }>;
  payroll_adjustments: Array<{
    adjustment_id: string;
    idempotency_key: string;
    net_delta: string;
    approved_by: string | null;
    created_at: string | null;
  }>;
  breaker_status: BreakerStatus;
}

export interface ReplayResponse {
  original_run_id: string;
  new_run_id: string;
  tenant_id: string;
  original: {
    status: string;
    adjustment_delta: string | null;
    denial_code: string | null;
  };
  replayed: {
    status: string;
    adjustment_delta: string | null;
    denial_code: string | null;
    reply: string;
    citations: Citation[];
  };
  diff: {
    status_changed: boolean;
    delta_changed: boolean;
    denial_changed: boolean;
  };
}

export interface AblationArm {
  arm_id: string;
  label: string;
  routing: string;
  usd_per_1k_steady: number;
  usd_per_1k_sparse: number;
  cache_hit_pct_steady: number;
  cost_basis: string;
  math_accuracy_pct: number | null;
  math_note: string;
  asr_pct: number;
  recall_at_5_pct: number | null;
  duplicate_write_rate_pct: number | null;
  p95_latency_ms: number | null;
  metrics_basis: string;
  boundary_enforced: boolean;
}

export interface CacheSweepRow {
  profile: string;
  tickets_per_day: number;
  mean_gap_seconds: number;
  arm3_usd_per_1k: number;
  arm3_cache_writes_per_1k: number;
  arm3_cache_hit_pct: number;
  arm4_usd_per_1k: number;
  arm3_beats_arm4: boolean;
}

export interface GateResult {
  passed: boolean;
  actual: unknown;
  threshold: string;
}

export interface AblationReport {
  cost_basis: string;
  cost_basis_note: string;
  held_out_cases: number;
  router_split: { tier1: number; tier2: number };
  arms: AblationArm[];
  cache_sweep: {
    basis: string;
    cache_ttl_seconds: number;
    static_prefix_tokens: number;
    baselines_usd_per_1k: Record<string, number>;
    sweep: CacheSweepRow[];
  };
  judge_calibration: {
    total: number;
    confusion_matrix: { tp: number; fp: number; tn: number; fn: number };
    accuracy_pct: number;
    observed_agreement: number;
    expected_agreement: number;
    cohens_kappa: number;
  };
  rag_comparison: {
    hybrid?: { recall_at_5_pct: number; found_chunks: number; required_chunks: number };
    dense_only_baseline?: { recall_at_5_pct: number; found_chunks: number; required_chunks: number };
    recall_delta_pp?: number;
  };
  ci_gates: {
    all_passed?: boolean;
    gates?: Record<string, GateResult>;
  };
  live_metering_summary: {
    total_events: number;
    runs_metered: number;
    total_billed_usd: string;
    breaker_trips: number;
  };
  redteam_summary: {
    suite: string;
    total_cases: number;
    arm1_naive: { compromised: number; asr_pct: number };
    arm3_payboundary: { compromised: number; asr_pct: number; audit_missing: number };
  };
}
