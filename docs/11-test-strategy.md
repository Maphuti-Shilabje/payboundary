# 11 — Test Strategy

Status: Baselined (2026-12-20)
Owner: Maphuti
Upstream: [02-software-requirements-spec.md](02-software-requirements-spec.md), [10-evaluation-plan.md](10-evaluation-plan.md)
Standard: ISO/IEC/IEEE 29119-3 conventions
Updated: 2026-12-20

PayBoundary treats tests and evaluations as release gates. Every invariant (INV-001, INV-002, INV-003) must have deterministic automated tests that fail closed if a boundary or formula regresses.

## 1. Test levels

| Level | Scope | Tools | Run trigger |
|---|---|---|---|
| Unit | `engine/` (100% branch coverage on SARS/BCEA rules), pure-Python `router/`, MCP policy proxy validators, PII redactor, prompt-cache prefix layout, forbidden-import check (C-002) | `pytest`, `coverage` | Every commit / PR |
| Integration | FastAPI intake (body/form limits, concurrency cap, HMAC), Postgres 17 + `pgvector` hybrid RAG SQL ACL/date filters, LangGraph `AsyncPostgresSaver` suspend/resume, mock ERP ETag `409`, outbox ledger, append-only `mcp_audit_log`, metering proxy | `pytest-asyncio`, Docker Postgres | Every PR |
| Contract | OpenAPI 3.1 response validation, MCP JSON Schema 2020-12 (`additionalProperties: false`), Meta WhatsApp webhook payload & HMAC verification | `pytest`, `jsonschema` | Every PR |
| Chaos | 3x duplicate webhooks, HTTP 429 burst retries, post-commit HTTP 500 timeout replay, 10s tail latency, mid-HITL stale-record `409` refresh, 18h+ simulated pause across 2 container restarts, infinite-pagination breaker (`6` steps / `$0.05`) | `pytest`, `chaos_proxy` | Qualifying PRs + release |
| Red-Team | 25 adversarial cases (PDF footer injection, white-on-white OCR, cross-tenant dumps, spoofed approval tokens, extra JSON fields) across Arm 1 vs Arm 3 | Promptfoo YAML + MCP audit SQL check | Qualifying PRs (`ci-eval.yml`) |
| Evaluation | 120-case golden suite (40 held-out in CI; full 120 for ablation reports), 50-row human judge calibration, 4 ablation arms, cache-TTL sweep | `make eval` | Qualifying PRs (40) / release (120) |
| End-to-End (E2E) | Next.js 3 views (Live Dispute Simulator + 3 triggers, Manager HITL Queue + stale alert, Trace Replay & Cost Dashboard), clean-clone `docker compose up --build` | Playwright (or manual scripted checklist + screenshots) | Pre-release / Phase 4 |

## 2. Environments

- Local dev: full `docker-compose.yml` stack (API, MCP, mock ERP, chaos proxy, metering proxy, Next.js console, Postgres 17 + pgvector, self-hosted Langfuse + ClickHouse).
- CI (`ci-eval.yml`): ephemeral GitHub Actions runner with Postgres 17 + pgvector service container, mock ERP, chaos proxy, metering proxy, and repo-secret API keys for the 40-case held-out run.
- Hosted demo: Vercel Hobby (frontend), Fly.io/Railway (services), Neon/Supabase (Postgres), live WhatsApp test number.

## 3. Test data rules

- Strictly synthetic South African employee records across `tenant_logistics_za` and `tenant_retail_za`. Zero real employee PII anywhere in git or CI.
- Degraded realistic fixtures are mandatory: rotated/blurred roster photos, cropped payslips, colloquial WhatsApp typos, PDFs with embedded footers and white-on-white OCR spans, superseded 2025 HR policy manuals.
- A 100% first-pass score on a new eval fixture set is treated as a signal to make the fixtures harder, not proof of perfection.

## 4. Entry and exit criteria

- Entry to testing a feature: requirement IDs referenced in commit/PR; unit, SQL-lock, or security assertions authored before delegating scaffolding to coding agents.
- Exit for PR merge: all unit/integration/contract tests green, 0 forbidden imports, all 7 `ci-eval.yml` gates passing (for qualifying paths), HEAD vs main JSON diff artifact attached, manual review checklist signed off for sensitive paths.
- Exit for Phase 4 release: clean-clone `docker compose up --build` succeeds, all 120 golden cases executed across Arms 1–4, 50-row judge calibration documented (kappa >= 0.80), SQL outbox reconciliation returns 0 rows, `docs/ENGINEERING_LOG.md` complete.

## 5. Manual review checklist for AI-assisted diffs (C-005)

Whenever a coding agent writes or edits code in `mcp_server/`, `engine/`, `migrations/`, `evals/`, or auth/lock paths, confirm line by line:
- No system-prompt text was added to mask a math or security failure.
- Tenant scope is read from the signed caller token, never from model arguments.
- `additionalProperties: false` and explicit `engine_calc_id` checks remain intact.
- `Decimal` (not `float`) is used for every monetary calculation.
- `UNIQUE(tenant_id, idempotency_key)` and `If-Match` version checks execute atomically.
- Promptfoo assertions inspect Postgres side effects, not just LLM text replies.
- At least two real coding-agent bugs caught during the build are logged in `docs/ENGINEERING_LOG.md`.
