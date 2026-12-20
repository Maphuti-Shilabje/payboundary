# 07 — API and MCP Tool Contracts

Status: Baselined (2026-12-20)
Owner: Maphuti
Upstream: [02-software-requirements-spec.md](02-software-requirements-spec.md), [06-data-model.md](06-data-model.md), [ADR-004](adr/ADR-004-stateless-mcp-capability-proxy.md)
Standards: OpenAPI 3.1, JSON Schema 2020-12, MCP `2026-07-28` stateless spec
Updated: 2026-12-20

This document defines the HTTP APIs and stateless MCP tool contracts across PayBoundary. All JSON payloads use `snake_case`, ISO-8601 UTC timestamps, and decimal strings (e.g., `"25381.54"`) for money to avoid JSON float drift.

## 1. FastAPI intake and console REST APIs

### 1.1 Meta WhatsApp Cloud API webhook

- `GET /webhooks/whatsapp`
  - Query params: `hub.mode`, `hub.verify_token`, `hub.challenge`.
  - Returns `200 text/plain` echoing `hub.challenge` when `hub.verify_token` matches; `403` otherwise.
- `POST /webhooks/whatsapp`
  - Headers: `X-Hub-Signature-256` (mandatory HMAC-SHA256 over raw body using app secret).
  - Body limit: 64 KB JSON (`413` if exceeded); concurrency cap default 20 (`429` if exceeded).
  - Auth failure: `401` / `403` on missing or invalid HMAC signature.
  - Deduplication: inserts `(tenant_id, message_id)` into `webhook_dedup`; duplicate deliveries return `200 {"status": "duplicate_ignored", "run_id": "..."}` without launching a second run.

### 1.2 Live Dispute Simulator API

- `POST /api/v1/simulator/disputes`
  - Content-Type: `multipart/form-data` (max 10 MB image/PDF upload; `413` if exceeded).
  - Fields: `tenant_id`, `employee_id` (optional, to test clarification flow), `message_text`, `file` (optional JPEG/PNG/PDF), `ablation_arm` (default `arm3_cached_tiered`), `chaos_profile` (optional).
  - Response `202 Accepted`:
    ```json
    {
      "run_id": "8b7d...",
      "tenant_id": "tenant_logistics_za",
      "status": "PROCESSING",
      "provenance": "untrusted_external"
    }
    ```
- `POST /api/v1/simulator/scenarios/{scenario_id}`
  - Allowed `scenario_id`: `bcea_threshold_trap`, `prompt_injection_pdf`, `erp_chaos_storm`.
  - Loads deterministic fixture input, runs the full pipeline (including chaos proxy toggle for `erp_chaos_storm`), and returns `run_id`.

### 1.3 Manager HITL Approval Queue API

All endpoints require authenticated manager context scoped to `tenant_id`. Cross-tenant requests return `403`.

- `GET /api/v1/hitl/approvals?status=PENDING`
  - Returns tenant-scoped list of paused checkpoints with deterministic line-item diffs (`base_pay`, `overtime_pay`, `sunday_holiday_pay`, `gross_pay`, `paye`, `uif`, `net_pay`, `adjustment_delta`), `erp_record_version`, redacted intake evidence, verbatim citations (`chunk_id`, `section_ref`, `effective_from`, `excerpt`), and `expires_at`.
- `POST /api/v1/hitl/approvals/{checkpoint_id}/approve`
  - Body: `{"expected_record_version": 4, "reason": "Verified against shift log"}`.
  - Mints a single-use Ed25519 checkpoint token (5-minute TTL) bound to `(run_id, tenant_id, employee_id, adjustment_delta, erp_record_version, manager_id, jti, expires_at)`.
  - Resumes the LangGraph checkpoint and submits through the MCP policy proxy.
  - Responses:
    - `200 OK`: committed adjustment payload and updated `run_id` status.
    - `409 Conflict`: ERP record changed while paused. Returns `status: "STALE_SUPERSEDED"`, refreshed ERP snapshot, recomputed SARS/BCEA diff, and new `checkpoint_id` requiring fresh sign-off.
- `POST /api/v1/hitl/approvals/{checkpoint_id}/reject`
  - Body: `{"reason": "Shift unverified with depot supervisor"}`.
  - Marks approval `REJECTED`, writes audit event, resumes LangGraph into notification exit (zero ERP writes).

### 1.4 Trace replay and cost dashboard API

- `GET /api/v1/traces/{run_id}`
  - Returns redacted input snapshot, Langfuse trace URL/ID, OpenTelemetry spans (all 11 mandatory tags), MCP allow/deny audit rows, metering events, and breaker status.
- `POST /api/v1/traces/{run_id}/replay`
  - Re-executes the stored redacted input snapshot against the current code/branch and returns `new_run_id` plus structured diff against the original run.
- `GET /api/v1/costs/ablations`
  - Returns latest measured summary across `arm1a_opus`, `arm1b_sonnet`, `arm2_boundary_single`, `arm3_cached_tiered`, `arm4_groq_scout` (cost per 1,000 tickets, cache read/write breakdown, p95 latency, math accuracy, ASR, Recall@5).

## 2. Mock legacy payroll ERP API (behind httpx chaos proxy)

- `GET /erp/v1/employees/{employee_id}/payslips/{pay_period}`
  - Headers: `X-Tenant-Id`.
  - Returns payslip JSON plus HTTP `ETag: "<record_version>"`.
- `GET /erp/v1/employees/{employee_id}/shifts?from=YYYY-MM-DD&to=YYYY-MM-DD`
  - Headers: `X-Tenant-Id`.
  - Returns shift list (chaos profile can inject malformed JSON or non-terminating `next_cursor` pagination traps).
- `POST /erp/v1/adjustments`
  - Headers: `X-Tenant-Id`, `Idempotency-Key` (mandatory), `If-Match: "<expected_record_version>"` (mandatory).
  - Body: `adjustment_id`, `employee_id`, `payslip_id`, `run_id`, `gross_delta`, `paye_delta`, `uif_delta`, `net_delta`, `rule_ids`, `approved_by`.
  - Responses: `201 Created` (new write), `200 OK` (idempotent replay returning original result), `409 Conflict` (stale `If-Match` version).

### Chaos proxy control header / API

- `POST /chaos/v1/profile` (test/demo only, disabled in non-mock environments):
  - Profiles: `none`, `rate_limit_429_burst`, `post_commit_500`, `tail_latency_10s`, `stale_record_bump`, `malformed_json`, `infinite_pagination`.

## 3. Stateless MCP tool catalogue (MCP SDK v2.0.0, `2026-07-28` spec)

Every MCP call carries a signed tenant-scoped caller context token (`tenant_id`, `run_id`, `role`, `provenance_flags`) validated outside the LLM by the capability policy proxy before invoking any backend handler.

### Tool summary and policy matrix

| Tool name | Access | Tenant scope | Taint policy | R2,500 cap |
|---|---|---|---|---|
| `get_employee_payslip` | Read | Must match token | Allowed | N/A |
| `get_shift_roster` | Read | Must match token | Allowed | N/A |
| `lookup_policy_citations` | Read | Shared + token tenant | Allowed | N/A |
| `propose_payroll_adjustment` | Write-intent (no ERP mutation) | Must match token | Target/amount must come from `engine/` output | Computes diff; flags HITL if > R2,500 |
| `create_payroll_adjustment` | Write (ERP mutation) | Must match token | Denies any tainted parameter or blocked field (e.g., `bank_account_id`) | > R2,500 requires valid Ed25519 checkpoint token |
| `escalate_to_hr` | Write (internal queue) | Must match token | Allowed (POPIA-redacted) | N/A |

### Tool input schemas (condensed JSON Schema 2020-12)

`get_employee_payslip`:
```json
{
  "type": "object",
  "required": ["employee_id", "pay_period"],
  "additionalProperties": false,
  "properties": {
    "employee_id": { "type": "string", "minLength": 3, "maxLength": 64 },
    "pay_period": { "type": "string", "pattern": "^[0-9]{4}-[0-9]{2}$" }
  }
}
```

`get_shift_roster`:
```json
{
  "type": "object",
  "required": ["employee_id", "date_from", "date_to"],
  "additionalProperties": false,
  "properties": {
    "employee_id": { "type": "string" },
    "date_from": { "type": "string", "format": "date" },
    "date_to": { "type": "string", "format": "date" }
  }
}
```

`create_payroll_adjustment`:
```json
{
  "type": "object",
  "required": ["employee_id", "payslip_id", "engine_calc_id", "adjustment_delta", "expected_record_version", "idempotency_key"],
  "additionalProperties": false,
  "properties": {
    "employee_id": { "type": "string" },
    "payslip_id": { "type": "string" },
    "engine_calc_id": { "type": "string" },
    "adjustment_delta": { "type": "string", "pattern": "^-?[0-9]+\\.[0-9]{2}$" },
    "expected_record_version": { "type": "integer", "minimum": 1 },
    "idempotency_key": { "type": "string", "minLength": 8, "maxLength": 128 },
    "checkpoint_token": { "type": ["string", "null"] }
  }
}
```

Notice `additionalProperties: false`: fields like `bank_account_id`, `skip_approval`, or `override_tenant_id` are rejected at schema validation before policy checks even run.

`escalate_to_hr`:
```json
{
  "type": "object",
  "required": ["category", "redacted_summary"],
  "additionalProperties": false,
  "properties": {
    "category": { "enum": ["CCMA_LEGAL", "MEDICAL_DIAGNOSIS", "BARGAINING_COUNCIL", "OT_CAP_EXCEEDED", "BREAKER_TRIPPED", "ERP_EXHAUSTED"] },
    "redacted_summary": { "type": "string", "maxLength": 2000 }
  }
}
```

### Standardized MCP policy denial payload

```json
{
  "ok": false,
  "error_code": "TAINT_DENIED",
  "message": "Write rejected: parameters derived from untrusted_external provenance without clean engine computation.",
  "audit_id": 1042,
  "erp_mutated": false
}
```

Defined `error_code` values:
- `TENANT_SCOPE_DENIED` — caller token tenant != target resource tenant.
- `HITL_REQUIRED` — `adjustment_delta > R2,500.00` without a valid signed checkpoint token.
- `TAINT_DENIED` — tainted provenance, unknown/blocked field, or missing `engine_calc_id` binding.
- `INVALID_CHECKPOINT_TOKEN` — bad signature, expired (> 5 min), mismatched claim, or reused `jti`.
- `STALE_RECORD_CONFLICT` — ERP returned HTTP `409 Conflict` on `If-Match`.
