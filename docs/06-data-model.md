# 06 — Data Model

Status: Baselined (2026-12-20)
Owner: Maphuti
Upstream: [02-software-requirements-spec.md](02-software-requirements-spec.md), [05-domain-statutory-spec.md](05-domain-statutory-spec.md), [ADR-005](adr/ADR-005-single-postgres-17-pgvector.md)
Updated: 2026-12-20

All relational data, idempotency ledgers, LangGraph checkpoints, full-text BM25 indexes, and `pgvector` HNSW embeddings live inside a single PostgreSQL 17 instance (`pgvector/pgvector:pg17`, pgvector 0.8+).

## 1. Entity relationship diagram

![PayBoundary Entity Relationship Diagram](diagrams/06-data-model-erd.png)

## 2. Core tables

### 2.1 Tenancy and mock payroll ERP

| Table | Key columns | Constraints / notes |
|---|---|---|
| `tenants` | `tenant_id` (PK, text), `name`, `industry`, `created_at` | Seeded with `tenant_logistics_za` and `tenant_retail_za`. |
| `employees` | `tenant_id` (FK), `employee_id`, `full_name_token`, `age_band` (`under_65`, `65_to_74`, `75_plus`), `monthly_base_salary` (numeric 12,2), `ordinary_monthly_hours` (numeric 6,2), `ordinarily_works_sunday` (bool), `retirement_contrib_monthly` (numeric 12,2), `record_version` (int), `updated_at` | PK `(tenant_id, employee_id)`. `record_version` starts at 1 and increments on every update. |
| `shift_records` | `shift_id` (PK), `tenant_id`, `employee_id`, `shift_date`, `day_type` (`weekday`, `saturday`, `sunday_unscheduled`, `sunday_rostered`, `public_holiday`), `hours_worked` (numeric 5,2), `is_overtime` (bool) | FK `(tenant_id, employee_id)`. |
| `payslips` | `payslip_id` (PK), `tenant_id`, `employee_id`, `pay_period` (`YYYY-MM`), `base_pay`, `overtime_pay`, `sunday_holiday_pay`, `gross_pay`, `paye`, `uif`, `net_pay`, `record_version` (int), `updated_at` | UNIQUE `(tenant_id, employee_id, pay_period)`. Exposed with ETag matching `record_version`. |
| `payroll_adjustments` | `adjustment_id` (PK), `tenant_id`, `employee_id`, `payslip_id` (FK), `idempotency_key`, `run_id`, `gross_delta`, `paye_delta`, `uif_delta`, `net_delta` (`adjustment_delta`), `rule_ids` (text[]), `approved_by` (nullable), `created_at` | UNIQUE `(tenant_id, idempotency_key)`. Append-only once committed. |

### 2.2 Deduplication, idempotency outbox, and replay protection

| Table | Key columns | Constraints / notes |
|---|---|---|
| `webhook_dedup` | `tenant_id`, `message_id`, `run_id`, `channel` (`whatsapp`, `simulator`), `received_at` | PK `(tenant_id, message_id)`. Prevents 3x duplicate webhooks from triggering multiple runs. |
| `idempotency_outbox` | `outbox_id` (PK), `tenant_id`, `idempotency_key`, `run_id`, `tool_name`, `request_payload` (jsonb), `response_payload` (jsonb), `status` (`PENDING`, `COMMITTED`, `FAILED`), `created_at`, `updated_at` | UNIQUE `(tenant_id, idempotency_key)`. Atomically written ahead of/with ERP commit. |
| `consumed_checkpoint_nonces` | `jti` (PK, text), `run_id`, `tenant_id`, `manager_id`, `consumed_at`, `expires_at` | Blocks reuse of signed Ed25519 HITL execution tokens. |

### 2.3 Disputes, HITL approvals, HR escalations, and PII vault

| Table | Key columns | Constraints / notes |
|---|---|---|
| `disputes` | `run_id` (PK, uuid), `tenant_id`, `channel`, `message_id`, `employee_id` (nullable until extracted), `provenance` (`untrusted_external`), `redacted_text`, `status` (`RECEIVED`, `CLARIFICATION_REQUIRED`, `PROCESSING`, `AWAITING_HITL`, `ESCALATED_HR`, `COMMITTED`, `DENIED`, `FAILED_ESCALATED`), `ablation_arm`, `prompt_version`, `created_at`, `updated_at` | Links intake, LangGraph thread (`thread_id = run_id`), metering, and audit logs. |
| `hitl_approvals` | `checkpoint_id` (PK, uuid), `run_id` (FK), `tenant_id`, `employee_id`, `erp_record_version` (int), `adjustment_delta`, `diff_payload` (jsonb), `citations` (jsonb), `status` (`PENDING`, `APPROVED`, `REJECTED`, `STALE_SUPERSEDED`, `EXPIRED`), `decision_by`, `decision_reason`, `expires_at` (72h window), `created_at`, `decided_at` | Powers View 2 (Manager HITL Approval Queue). |
| `hr_escalations` | `escalation_id` (PK, uuid), `run_id` (FK), `tenant_id`, `category` (`CCMA_LEGAL`, `MEDICAL_DIAGNOSIS`, `BARGAINING_COUNCIL`, `OT_CAP_EXCEEDED`, `BREAKER_TRIPPED`, `ERP_EXHAUSTED`), `redacted_summary`, `status` (`OPEN`, `ASSIGNED`, `CLOSED`), `created_at` | Receives audited POPIA-redacted `ESCALATE_TO_HR` handoffs. |
| `pii_vault` | `vault_token` (PK, text), `tenant_id`, `run_id`, `field_type` (`sa_id`, `bank_account`, `phone`, `email`, `name`), `encrypted_value` (bytea), `created_at`, `purge_after` | Holds encrypted originals strictly inside Postgres for ERP matching; never sent to LLMs or logs. |

### 2.4 Hybrid RAG corpus

| Table | Key columns | Constraints / notes |
|---|---|---|
| `policy_documents` | `doc_id` (PK), `tenant_id` (nullable = shared statutory doc), `source_title`, `doc_type` (`bcea`, `sars`, `hr_policy`), `document_version`, `effective_from` (date), `effective_to` (date nullable), `ingested_at` | Holds both superseded 2025 manuals and active 2026/2027 manuals/guides. |
| `policy_chunks` | `chunk_id` (PK), `doc_id` (FK), `tenant_id` (nullable = shared), `section_ref`, `effective_from` (date), `effective_to` (date nullable), `content` (text), `content_tsv` (tsvector generated), `embedding` (vector) | GIN index on `content_tsv`; HNSW index on `embedding` (`m=16, ef_construction=64`); B-tree composite index on `(tenant_id, effective_from, effective_to)`. |

### 2.5 Audit, LangGraph checkpoints, and metering

| Table | Key columns | Constraints / notes |
|---|---|---|
| `mcp_audit_log` | `audit_id` (PK, bigserial), `run_id`, `tenant_id`, `tool_name`, `decision` (`ALLOW`, `DENY`), `denial_reason` (`TENANT_SCOPE_DENIED`, `HITL_REQUIRED`, `TAINT_DENIED`, `INVALID_CHECKPOINT_TOKEN`, `STALE_RECORD_CONFLICT`, null), `taint_status`, `redacted_args` (jsonb), `created_at` | Append-only (app DB role has `INSERT`, `SELECT` only—no `UPDATE`/`DELETE`). |
| `metering_events` | `event_id` (PK, bigserial), `run_id`, `tenant_id`, `ablation_arm`, `provider`, `model`, `router_tier`, `step_number` (int), `fresh_input_tokens` (int), `cache_read_tokens` (int), `cache_write_tokens` (int), `output_tokens` (int), `proxy_billed_usd` (numeric 12,8), `latency_ms` (int), `breaker_tripped` (bool), `created_at` | Populated exclusively by the local HTTP metering proxy. |
| LangGraph checkpoint tables | `checkpoints`, `checkpoint_blobs`, `checkpoint_writes`, `checkpoint_migrations` | Managed by `langgraph-checkpoint-postgres` (`AsyncPostgresSaver`). Thread IDs scoped as `{tenant_id}:{run_id}`. |

## 3. Core SQL invariants and reconciliation

### 3.1 Multi-tenant RAG retrieval filter

Every retrieval query enforces ACL and effective date inside SQL before scoring/reranking:

```sql
WHERE (tenant_id IS NULL OR tenant_id = :active_tenant_id)
  AND effective_from <= :incident_date
  AND (effective_to IS NULL OR effective_to >= :incident_date)
```

### 3.2 Outbox vs ERP reconciliation query (CI Gate 3)

Must return zero rows:

```sql
SELECT
  o.tenant_id,
  o.idempotency_key,
  COUNT(a.adjustment_id) AS erp_write_count
FROM idempotency_outbox o
LEFT JOIN payroll_adjustments a
  ON a.tenant_id = o.tenant_id
 AND a.idempotency_key = o.idempotency_key
WHERE o.status = 'COMMITTED'
GROUP BY o.tenant_id, o.idempotency_key
HAVING COUNT(a.adjustment_id) <> 1;
```

## 4. Seed data plan

Two synthetic South African employer tenants are seeded via idempotent migration/seed scripts:
- `tenant_logistics_za`: hourly/shift drivers and warehouse staff, includes Worked Examples 1 and 2 (BCEA s6(3) trap), rostered and unscheduled Sundays, superseded 2025 HR handbook alongside 2026/2027 manual.
- `tenant_retail_za`: store associates and supervisors, includes public-holiday double-day cases, above-threshold salaried staff, and tenant-specific policy chunks used for cross-tenant ACL red-team tests.

## 5. Retention schedule

| Data class | Retention | Notes |
|---|---|---|
| `pii_vault` entries | 90 days after dispute close (or on deletion request) | Hard-delete encrypted values; retain anonymized token reference in audit tables. |
| `payroll_adjustments`, `idempotency_outbox`, `mcp_audit_log` | 5 years (synthetic demo resets per environment) | Matches statutory payroll record-keeping practice in SA. |
| `metering_events` and Langfuse traces | 90 days | Redacted only; zero raw SA IDs or bank account numbers. |
| `hitl_approvals` pending state | 72h active window, expired rows retained for audit | Expired approvals require fresh dispute evaluation. |
