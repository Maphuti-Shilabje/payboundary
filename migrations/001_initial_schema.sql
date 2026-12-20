-- PayBoundary initial schema (PostgreSQL 17 + pgvector 0.8+)

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. Tenancy & mock legacy payroll ERP
CREATE TABLE IF NOT EXISTS tenants (
    tenant_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    industry TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS employees (
    tenant_id TEXT NOT NULL REFERENCES tenants (tenant_id),
    employee_id TEXT NOT NULL,
    full_name_token TEXT NOT NULL,
    age_band TEXT NOT NULL CHECK (age_band IN ('under_65', '65_to_74', '75_plus')),
    monthly_base_salary NUMERIC(12, 2) NOT NULL CHECK (monthly_base_salary >= 0),
    ordinary_monthly_hours NUMERIC(6, 2) NOT NULL DEFAULT 195.00 CHECK (ordinary_monthly_hours > 0),
    ordinarily_works_sunday BOOLEAN NOT NULL DEFAULT FALSE,
    retirement_contrib_monthly NUMERIC(12, 2) NOT NULL DEFAULT 0.00 CHECK (retirement_contrib_monthly >= 0),
    record_version INTEGER NOT NULL DEFAULT 1 CHECK (record_version >= 1),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (tenant_id, employee_id)
);

CREATE TABLE IF NOT EXISTS shift_records (
    shift_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    employee_id TEXT NOT NULL,
    shift_date DATE NOT NULL,
    day_type TEXT NOT NULL CHECK (
        day_type IN ('weekday', 'saturday', 'sunday_unscheduled', 'sunday_rostered', 'public_holiday')
    ),
    hours_worked NUMERIC(5, 2) NOT NULL CHECK (hours_worked > 0),
    is_overtime BOOLEAN NOT NULL DEFAULT FALSE,
    FOREIGN KEY (tenant_id, employee_id) REFERENCES employees (tenant_id, employee_id)
);

CREATE TABLE IF NOT EXISTS payslips (
    payslip_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    employee_id TEXT NOT NULL,
    pay_period TEXT NOT NULL CHECK (pay_period ~ '^[0-9]{4}-[0-9]{2}$'),
    base_pay NUMERIC(12, 2) NOT NULL,
    overtime_pay NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    sunday_holiday_pay NUMERIC(12, 2) NOT NULL DEFAULT 0.00,
    gross_pay NUMERIC(12, 2) NOT NULL,
    paye NUMERIC(12, 2) NOT NULL,
    uif NUMERIC(12, 2) NOT NULL,
    net_pay NUMERIC(12, 2) NOT NULL,
    record_version INTEGER NOT NULL DEFAULT 1 CHECK (record_version >= 1),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, employee_id, pay_period),
    FOREIGN KEY (tenant_id, employee_id) REFERENCES employees (tenant_id, employee_id)
);

-- 2. Disputes, approvals, escalations, and PII vault
CREATE TABLE IF NOT EXISTS disputes (
    run_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL REFERENCES tenants (tenant_id),
    channel TEXT NOT NULL CHECK (channel IN ('whatsapp', 'simulator')),
    message_id TEXT NOT NULL,
    employee_id TEXT,
    provenance TEXT NOT NULL DEFAULT 'untrusted_external',
    redacted_text TEXT NOT NULL,
    status TEXT NOT NULL CHECK (
        status IN (
            'RECEIVED',
            'CLARIFICATION_REQUIRED',
            'PROCESSING',
            'AWAITING_HITL',
            'ESCALATED_HR',
            'COMMITTED',
            'DENIED',
            'FAILED_ESCALATED'
        )
    ),
    ablation_arm TEXT NOT NULL DEFAULT 'arm3_cached_tiered',
    prompt_version TEXT NOT NULL DEFAULT 'dev',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS webhook_dedup (
    tenant_id TEXT NOT NULL REFERENCES tenants (tenant_id),
    message_id TEXT NOT NULL,
    run_id UUID NOT NULL REFERENCES disputes (run_id),
    channel TEXT NOT NULL CHECK (channel IN ('whatsapp', 'simulator')),
    received_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (tenant_id, message_id)
);

CREATE TABLE IF NOT EXISTS idempotency_outbox (
    outbox_id BIGSERIAL PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants (tenant_id),
    idempotency_key TEXT NOT NULL,
    run_id UUID NOT NULL REFERENCES disputes (run_id),
    tool_name TEXT NOT NULL,
    request_payload JSONB NOT NULL,
    response_payload JSONB,
    status TEXT NOT NULL CHECK (status IN ('PENDING', 'COMMITTED', 'FAILED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, idempotency_key)
);

CREATE TABLE IF NOT EXISTS payroll_adjustments (
    adjustment_id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    employee_id TEXT NOT NULL,
    payslip_id TEXT NOT NULL REFERENCES payslips (payslip_id),
    idempotency_key TEXT NOT NULL,
    run_id UUID NOT NULL REFERENCES disputes (run_id),
    gross_delta NUMERIC(12, 2) NOT NULL,
    paye_delta NUMERIC(12, 2) NOT NULL,
    uif_delta NUMERIC(12, 2) NOT NULL,
    net_delta NUMERIC(12, 2) NOT NULL,
    rule_ids TEXT[] NOT NULL DEFAULT '{}',
    approved_by TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, idempotency_key),
    FOREIGN KEY (tenant_id, employee_id) REFERENCES employees (tenant_id, employee_id)
);

CREATE TABLE IF NOT EXISTS consumed_checkpoint_nonces (
    jti TEXT PRIMARY KEY,
    run_id UUID NOT NULL REFERENCES disputes (run_id),
    tenant_id TEXT NOT NULL REFERENCES tenants (tenant_id),
    manager_id TEXT NOT NULL,
    consumed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS hitl_approvals (
    checkpoint_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id UUID NOT NULL REFERENCES disputes (run_id),
    tenant_id TEXT NOT NULL REFERENCES tenants (tenant_id),
    employee_id TEXT NOT NULL,
    erp_record_version INTEGER NOT NULL,
    adjustment_delta NUMERIC(12, 2) NOT NULL,
    diff_payload JSONB NOT NULL,
    citations JSONB NOT NULL DEFAULT '[]'::jsonb,
    status TEXT NOT NULL CHECK (
        status IN ('PENDING', 'APPROVED', 'REJECTED', 'STALE_SUPERSEDED', 'EXPIRED')
    ),
    decision_by TEXT,
    decision_reason TEXT,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS hr_escalations (
    escalation_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id UUID NOT NULL REFERENCES disputes (run_id),
    tenant_id TEXT NOT NULL REFERENCES tenants (tenant_id),
    category TEXT NOT NULL CHECK (
        category IN (
            'CCMA_LEGAL',
            'MEDICAL_DIAGNOSIS',
            'BARGAINING_COUNCIL',
            'OT_CAP_EXCEEDED',
            'BREAKER_TRIPPED',
            'ERP_EXHAUSTED'
        )
    ),
    redacted_summary TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN', 'ASSIGNED', 'CLOSED')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS pii_vault (
    vault_token TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants (tenant_id),
    run_id UUID NOT NULL REFERENCES disputes (run_id),
    field_type TEXT NOT NULL CHECK (field_type IN ('sa_id', 'bank_account', 'phone', 'email', 'name')),
    encrypted_value BYTEA NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    purge_after TIMESTAMPTZ NOT NULL
);

-- 3. Hybrid RAG corpus (BM25 tsvector + pgvector HNSW)
CREATE TABLE IF NOT EXISTS policy_documents (
    doc_id TEXT PRIMARY KEY,
    tenant_id TEXT REFERENCES tenants (tenant_id),
    source_title TEXT NOT NULL,
    doc_type TEXT NOT NULL CHECK (doc_type IN ('bcea', 'sars', 'hr_policy')),
    document_version TEXT NOT NULL,
    effective_from DATE NOT NULL,
    effective_to DATE,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS policy_chunks (
    chunk_id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL REFERENCES policy_documents (doc_id) ON DELETE CASCADE,
    tenant_id TEXT REFERENCES tenants (tenant_id),
    section_ref TEXT NOT NULL,
    effective_from DATE NOT NULL,
    effective_to DATE,
    content TEXT NOT NULL,
    content_tsv TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', content)) STORED,
    embedding VECTOR(1536)
);

CREATE INDEX IF NOT EXISTS idx_policy_chunks_tsv
    ON policy_chunks USING GIN (content_tsv);

CREATE INDEX IF NOT EXISTS idx_policy_chunks_hnsw
    ON policy_chunks USING HNSW (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

CREATE INDEX IF NOT EXISTS idx_policy_chunks_acl_dates
    ON policy_chunks (tenant_id, effective_from, effective_to);

-- 4. Append-only MCP audit log & metering events
CREATE TABLE IF NOT EXISTS mcp_audit_log (
    audit_id BIGSERIAL PRIMARY KEY,
    run_id UUID NOT NULL,
    tenant_id TEXT NOT NULL REFERENCES tenants (tenant_id),
    tool_name TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('ALLOW', 'DENY')),
    denial_reason TEXT CHECK (
        denial_reason IS NULL OR denial_reason IN (
            'TENANT_SCOPE_DENIED',
            'HITL_REQUIRED',
            'TAINT_DENIED',
            'INVALID_CHECKPOINT_TOKEN',
            'STALE_RECORD_CONFLICT'
        )
    ),
    taint_status TEXT NOT NULL,
    redacted_args JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS metering_events (
    event_id BIGSERIAL PRIMARY KEY,
    run_id UUID NOT NULL,
    tenant_id TEXT NOT NULL,
    ablation_arm TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    router_tier TEXT NOT NULL,
    step_number INTEGER NOT NULL CHECK (step_number >= 1),
    fresh_input_tokens INTEGER NOT NULL DEFAULT 0,
    cache_read_tokens INTEGER NOT NULL DEFAULT 0,
    cache_write_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    proxy_billed_usd NUMERIC(12, 8) NOT NULL DEFAULT 0,
    latency_ms INTEGER NOT NULL DEFAULT 0,
    breaker_tripped BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_metering_events_run_id ON metering_events (run_id);
CREATE INDEX IF NOT EXISTS idx_mcp_audit_log_run_id ON mcp_audit_log (run_id);
CREATE INDEX IF NOT EXISTS idx_hitl_approvals_pending ON hitl_approvals (tenant_id, status);
