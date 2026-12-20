# 13 — Deployment and Operations

Status: Baselined (2026-12-20)
Owner: Maphuti
Upstream: [03-architecture-arc42.md](03-architecture-arc42.md), [12-observability-slos.md](12-observability-slos.md)
Updated: 2026-12-20

## 1. Local Docker Compose topology

Running `docker compose up --build` from a clean clone starts the full stack on one internal bridge network:

| Service | Internal port | Host port | Role |
|---|---|---|---|
| `postgres` (`pgvector/pgvector:pg17`) | 5432 | 5432 | Single DB for ERP, ledger, checkpoints, BM25, HNSW, audit, metering |
| `api` (FastAPI 0.168.3) | 8000 | 8000 | Intake, webhooks, simulator, HITL queue API, trace replay API, LangGraph orchestrator |
| `mcp_server` (MCP SDK v2.0.0) | 8001 | — | Stateless MCP server + external capability policy proxy |
| `chaos_proxy` (`httpx`) | 8002 | 8002 | Toggleable fault injection between MCP and mock ERP |
| `mock_erp` | 8003 | — | Multi-tenant optimistic-locked payroll ERP |
| `metering_proxy` | 8004 | 8004 | LLM egress proxy recording exact tokens/USD + 6-step / $0.05 breakers |
| `web` (Next.js 16.5.2) | 3000 | 3000 | 3-view console (Simulator, HITL Queue, Trace Replay & Cost Dashboard) |
| `langfuse` (MIT) + `clickhouse` | 3000 / 8123 | 3001 | Self-hosted OTel tracing and trace inspection UI |

Standard Make targets:
- `make up` — `docker compose up --build` with migrations and synthetic seed for `tenant_logistics_za` and `tenant_retail_za`.
- `make eval` — runs the golden suite and emits a versioned JSON artifact comparing HEAD vs main.
- `make redteam` — runs the Promptfoo OWASP suite plus MCP audit SQL verification.
- `make test` — runs unit, integration, contract, and chaos pytest suites.

## 2. Hosted deployment topology

Target budget: <= $30 USD total across the 4-week build/eval window using free/hobby tiers plus API eval credits:
- Frontend (`web/`): Vercel Hobby tier.
- Backend services (`api`, `mcp_server`, `chaos_proxy`, `metering_proxy`, `mock_erp`): Fly.io or Railway low-cost containers.
- Database: Neon or Supabase Postgres 17 with `pgvector` enabled.
- Messaging: Meta WhatsApp Cloud API (free tier ~1,000 user-initiated service conversations/month) pointed at `https://<backend-host>/webhooks/whatsapp`.
- Observability: self-hosted Langfuse + ClickHouse stays in Docker Compose locally (or on a small separate host if free-tier RAM is tight).

## 3. Secrets and configuration

Committed template: `.env.example` (never commit `.env` or `.env.local`).
Required variables:
- `DATABASE_URL` — Postgres 17 connection string (separate app role without UPDATE/DELETE on `mcp_audit_log`).
- `ANTHROPIC_API_KEY`, `GROQ_API_KEY` — consumed only by `metering_proxy`.
- `WHATSAPP_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`.
- `HITL_ED25519_PRIVATE_KEY` — mounted only in `api` (approval minting service).
- `HITL_ED25519_PUBLIC_KEY` — mounted read-only in `mcp_server`.
- `PII_VAULT_ENCRYPTION_KEY` — used to encrypt/decrypt `pii_vault` values.
- `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST`.
- `MAX_JSON_BODY_BYTES=65536`, `MAX_UPLOAD_BYTES=10485760`, `INTAKE_MAX_CONCURRENCY=20`.
- `CHAOS_ENDPOINTS_ENABLED=false` in non-demo environments.

## 4. CI/CD pipeline (`ci-eval.yml`)

Path triggers on pull requests: `prompts/`, `tools/`, `retrieval/`, `router/`, `engine/`.
Stages:
1. Lint, type checks, and forbidden-import check (C-002: no LangGraph/LangChain inside `engine/`, `router/`, or policy validator).
2. Spin up Postgres 17 + `pgvector` service container, run migrations + seed.
3. Run unit, integration, contract, and chaos test suites (`pytest`).
4. Run 40-case held-out golden eval (`make eval --split held_out`) through `metering_proxy`.
5. Run Promptfoo OWASP red-team suite + Postgres audit assertions (`make redteam`).
6. Evaluate all 7 CI gates (Doc 10 §3). Block merge on any failure.
7. Upload HEAD vs main JSON diff artifact and post cost-delta comment on the PR.

## 5. Operational runbooks

### Runbook 1: Prompt cache hit-rate drop (< 40%)
1. Check `metering_events` for `cache_read_tokens` vs `cache_write_tokens` by `prompt_version`.
2. Inspect recent commits touching prompt builders or tool schemas.
3. Confirm no dynamic field (`timestamp`, `message_id`, `tenant_id`, `employee_id`) moved above the cache breakpoint.
4. Check request arrival interval (if gaps exceed 5 minutes, 5-min TTL misses are expected cold starts).

### Runbook 2: Mock ERP 429/500 outage or chaos storm
1. Verify `chaos_proxy` active profile (`GET /chaos/v1/profile` in dev/demo).
2. Confirm retries use exponential backoff with jitter and keep the original `Idempotency-Key`.
3. Run the SQL outbox reconciliation query (Doc 06 §3.2) to verify zero duplicate writes.
4. Confirm exhausted requests land cleanly in `hr_escalations` (`ERP_EXHAUSTED`).

### Runbook 3: Optimistic-lock 409 conflict spike during HITL
1. Query `hitl_approvals` where `status = 'STALE_SUPERSEDED'`.
2. Confirm the system re-fetched the new `record_version`, recomputed the statutory diff, invalidated the old Ed25519 token, and created a fresh `PENDING` row.
3. Investigate why ERP payroll records are mutating rapidly mid-approval window.

### Runbook 4: Runaway loop / circuit breaker trip
1. Filter `metering_events` where `breaker_tripped = true`.
2. Open the linked `run_id` in Langfuse to check whether a tool returned malformed JSON or non-terminating pagination.
3. Confirm the external proxy stopped execution at step 6 or $0.05 USD and created an `hr_escalations` (`BREAKER_TRIPPED`) row.

### Runbook 5: MCP security / taint denial incident
1. Query `mcp_audit_log` for `TENANT_SCOPE_DENIED`, `TAINT_DENIED`, or `INVALID_CHECKPOINT_TOKEN`.
2. Verify `payroll_adjustments` has zero rows linked to the denied `run_id`.
3. If `INVALID_CHECKPOINT_TOKEN` or `TENANT_SCOPE_DENIED` appears unexpectedly from internal services, rotate Ed25519 and caller-context signing keys and inspect recent auth diffs.

### Runbook 6: LangGraph checkpoint recovery after redeploy
1. Check `api` startup logs for clean `AsyncPostgresSaver` schema check and DB connection pool readiness.
2. Query `hitl_approvals WHERE status = 'PENDING'` and confirm matching checkpoint rows exist in LangGraph tables for `{tenant_id}:{run_id}`.
3. Resume one test approval in staging to verify state restoration and token verification.
