-- Persisted pure-Python statutory calculation records bound to MCP write checks.

CREATE TABLE IF NOT EXISTS engine_calculations (
    engine_calc_id TEXT PRIMARY KEY,
    run_id UUID NOT NULL REFERENCES disputes (run_id),
    tenant_id TEXT NOT NULL REFERENCES tenants (tenant_id),
    employee_id TEXT NOT NULL,
    payslip_id TEXT NOT NULL,
    erp_record_version INTEGER NOT NULL,
    gross_delta NUMERIC(12, 2) NOT NULL,
    paye_delta NUMERIC(12, 2) NOT NULL,
    uif_delta NUMERIC(12, 2) NOT NULL,
    adjustment_delta NUMERIC(12, 2) NOT NULL,
    requires_hitl BOOLEAN NOT NULL,
    rule_ids TEXT[] NOT NULL DEFAULT '{}',
    compliance_flags TEXT[] NOT NULL DEFAULT '{}',
    diff_payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_engine_calculations_run_id
    ON engine_calculations (run_id);
