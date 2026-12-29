from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"


def test_initial_schema_enforces_core_invariants() -> None:
    sql = (MIGRATIONS_DIR / "001_initial_schema.sql").read_text(encoding="utf-8")
    assert "CREATE EXTENSION IF NOT EXISTS vector;" in sql
    assert "PRIMARY KEY (tenant_id, message_id)" in sql
    assert "UNIQUE (tenant_id, idempotency_key)" in sql
    assert "USING GIN (content_tsv)" in sql
    assert "USING HNSW (embedding vector_cosine_ops)" in sql
    assert "m = 16, ef_construction = 64" in sql
    for table in (
        "tenants",
        "employees",
        "shift_records",
        "payslips",
        "payroll_adjustments",
        "webhook_dedup",
        "idempotency_outbox",
        "consumed_checkpoint_nonces",
        "disputes",
        "hitl_approvals",
        "hr_escalations",
        "pii_vault",
        "policy_documents",
        "policy_chunks",
        "mcp_audit_log",
        "metering_events",
    ):
        assert f"CREATE TABLE IF NOT EXISTS {table} " in sql


def test_seed_contains_two_tenants_and_temporal_policies() -> None:
    seed = (MIGRATIONS_DIR / "002_seed_tenants.sql").read_text(encoding="utf-8")
    assert "tenant_logistics_za" in seed
    assert "tenant_retail_za" in seed
    assert "R350,000" in seed
    assert "R430,000" in seed
    assert "GN 7384" in seed
    assert "ON CONFLICT" in seed


def test_reconcile_query_checks_exact_one_write() -> None:
    sql = (MIGRATIONS_DIR / "reconcile_outbox.sql").read_text(encoding="utf-8")
    assert "idempotency_outbox" in sql
    assert "payroll_adjustments" in sql
    assert "HAVING COUNT(a.adjustment_id) <> 1" in sql


def test_engine_calculations_migration_defines_binding_table() -> None:
    sql = (MIGRATIONS_DIR / "003_engine_calculations.sql").read_text(encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS engine_calculations" in sql
    for col in (
        "engine_calc_id TEXT PRIMARY KEY",
        "run_id UUID NOT NULL REFERENCES disputes (run_id)",
        "tenant_id TEXT NOT NULL REFERENCES tenants (tenant_id)",
        "employee_id TEXT NOT NULL",
        "payslip_id TEXT NOT NULL",
        "erp_record_version INTEGER NOT NULL",
        "adjustment_delta NUMERIC(12, 2) NOT NULL",
        "requires_hitl BOOLEAN NOT NULL",
        "diff_payload JSONB NOT NULL",
    ):
        assert col in sql
    assert "idx_engine_calculations_run_id" in sql


def test_audit_role_migration_is_append_only() -> None:
    sql = (MIGRATIONS_DIR / "005_audit_role.sql").read_text(encoding="utf-8")
    assert "payboundary_audit_writer" in sql
    assert "GRANT SELECT, INSERT ON TABLE mcp_audit_log" in sql
    assert "mcp_audit_log_audit_id_seq" in sql
    assert "REVOKE UPDATE, DELETE, TRUNCATE ON TABLE mcp_audit_log" in sql
