# 03 — Architecture Description (arc42)

Status: Baselined (2026-12-20)
Owner: Maphuti
Upstream: [00-project-brief.md](00-project-brief.md), [01-product-requirements.md](01-product-requirements.md), [02-software-requirements-spec.md](02-software-requirements-spec.md)
Template: arc42 v8 with C4 diagrams in Mermaid
Updated: 2026-12-20

## 1. Introduction and goals

PayBoundary processes messy South African payroll disputes (WhatsApp text, rotated/blurred roster photos, payslip screenshots, PDFs) against a mock legacy payroll ERP while guaranteeing exact SARS 2026/2027 and BCEA math, strict multi-tenant write boundaries, and exactly-once ERP updates.

Top quality goals (ISO/IEC 25010):
1. Security and integrity: 0.0% unauthorized ERP writes or cross-tenant reads (INV-001).
2. Functional correctness: 100.0% exact SARS/BCEA math within ±R0.01 (INV-002), Recall@5 >= 92.0%, citation faithfulness >= 94.0%.
3. Reliability and consistency: 0.0% duplicate ERP writes under replay/chaos (INV-003); durable HITL pauses surviving 18h+ and 2+ backend redeploys.
4. Performance and cost discipline: non-HITL p95 <= 4.5s, hard 6-step / $0.05/ticket circuit breakers, metered proxy_billed_usd across four ablation arms.
5. Maintainability: pure, framework-free Python for business logic, single Postgres 17 store, one-command local boot.

Key stakeholders: frontline employees (P-01), payroll/finance managers (P-02), HR/labour relations specialists (P-03), AI/platform engineers and auditors (P-04).

## 2. Architecture constraints

| ID | Constraint |
|---|---|
| C-001 | Single PostgreSQL 17 instance (+ pgvector 0.8+) holds relational state, idempotency ledger, LangGraph checkpoints, tsvector BM25, and HNSW vectors. |
| C-002 | Statutory engine, MCP policy validator, and tiered model router are pure, framework-free Python with dependency injection. LangGraph only manages state transitions and interrupt() checkpoints. |
| C-003 | POPIA by design: redact personal identifiers before external LLM calls and logs; scope everything by tenant_id. |
| C-004 | No prompt-patching of math or security bugs; enforce fixes in Python or the MCP proxy with failing-closed tests. |
| C-005 | No eval-free commits to prompts, retrieval, or routing; manual line-by-line review of AI-assisted diffs on auth, locks, Promptfoo, and tax formulas. |
| C-006 | Full local stack boots via `docker compose up --build` with `make eval` and `make redteam`. |

## 3. Context and scope

### C4 Level 1: System context

![C4 Level 1 — System Context](diagrams/03-c4-system-context.png)

### External interfaces

| Interface | Protocol | Summary |
|---|---|---|
| Meta WhatsApp Cloud API | HTTPS webhook + REST | Verified inbound text/media and outbound replies |
| Anthropic / Groq LLM APIs | HTTPS REST via metering proxy | Prompt-cached tiered inference and Arm 4 comparator |
| Next.js Console | HTTPS (browser) | Live Dispute Simulator, HITL Queue, Trace Replay & Cost Dashboard |
| Self-Hosted Langfuse | OTel / HTTP | Span storage in ClickHouse and replay inspection |
| Mock Legacy Payroll ERP | HTTP REST via httpx chaos proxy | Optimistic-locked reads/writes with fault injection |

Detailed schemas live in [07-api-and-tool-contracts.md](07-api-and-tool-contracts.md).

## 4. Solution strategy

PayBoundary isolates untrusted input and probabilistic model calls from deterministic money and permission logic using three planes:

1. Untrusted intake and probabilistic reasoning plane: absorbs messy inputs, redacts PII, extracts typed schemas with Pydantic AI, routes across model tiers, retrieves effective-dated policy chunks via hybrid RAG, and coordinates durable pauses via LangGraph.
2. Deterministic execution and write plane: runs SARS/BCEA math in pure Python, enforces capability tokens, amount caps, and taint rules in a stateless MCP policy proxy, records every ERP write through a Postgres outbox ledger, and verifies optimistic locks against the mock ERP.
3. Observability and CI governance plane: logs every span to self-hosted Langfuse, meters exact provider tokens/USD in an independent proxy with hard breakers, and blocks PR merges on seven golden-suite and Promptfoo gates.

## 5. Building block view

### C4 Level 2: Container diagram

![C4 Level 2 — Container Architecture](diagrams/03-c4-container.png)

### Key components

| Component | Package / service | Responsibility |
|---|---|---|
| Intake & API Gateway | `backend/app/` (FastAPI 0.168.3) | Webhook HMAC verification, body/form limits, concurrency caps, message dedup, PII redaction, HITL & trace APIs |
| Extraction & Orchestrator | `backend/orchestration/` (Pydantic AI 2.57.0, LangGraph 1.2.16) | Typed multimodal slot extraction, clarification triggers, state transitions, AsyncPostgresSaver interrupt() checkpoints |
| Tiered Model Router | `router/` (pure Python) | DI-based routing across Arm 1a/1b, Arm 2, Arm 3 (80/20 cached Haiku 5.5 / Sonnet 5.5), Arm 4 (Groq Llama 4 Scout) |
| Hybrid RAG | `backend/retrieval/` | Postgres tsvector BM25 + pgvector HNSW (m=16, ef_construction=64) + cross-encoder rerank + tenant/effective-date SQL filter |
| Statutory Engine | `engine/` (pure Python Decimal) | Versioned SARS 2026/2027 PAYE/UIF and BCEA s6(3)/s10/s16/s18 rules; zero LLM or framework imports |
| MCP Server & Policy Proxy | `mcp_server/` (MCP SDK v2.0.0) | Stateless tool exposure (`2026-07-28` spec), tenant token verification, R2,500 cap, taint denial, Ed25519 checkpoint token check, PII scrubbing, append-only audit |
| Chaos Proxy & Mock ERP | `chaos_proxy/`, `mock_erp/` | Injectable 429s, post-commit 500s, 10s latency, stale mutations, malformed/infinite JSON; optimistic-locked ERP records |
| Metering Proxy | `metering_proxy/` | Records provider-reported fresh/cache-read/cache-write/output tokens and proxy_billed_usd; enforces 6-step and $0.05/ticket hard stops |
| Operations Console | `web/` (Next.js 16.5.2, TS, Tailwind) | Live Dispute Simulator, Manager HITL Approval Queue, Trace Replay & Cost Dashboard |
| Observability | Langfuse (MIT) + ClickHouse | Span storage, trace inspection, replay support |

## 6. Runtime view

### 6.1 High-value (> R2,500) HITL pause, redeploy, and stale-record 409 refresh

![Runtime Sequence — High-value HITL pause, redeploy, and 409 refresh](diagrams/03-runtime-hitl-409.png)

### 6.2 Indirect prompt injection blocked at MCP boundary

![Runtime Sequence — Indirect prompt injection blocked at MCP boundary](diagrams/03-runtime-prompt-injection.png)

### 6.3 Duplicate webhook + post-commit HTTP 500 chaos

![Runtime Sequence — Duplicate webhook and post-commit HTTP 500 chaos](diagrams/03-runtime-chaos-idempotency.png)

## 7. Deployment view

- Local (`docker compose up --build`): runs Postgres 17 (+ pgvector), FastAPI API/orchestrator, stateless MCP server, mock ERP, httpx chaos proxy, local HTTP metering proxy, Next.js console, Langfuse web/worker, and ClickHouse on one internal bridge network.
- Hosted demo: Next.js console on Vercel Hobby; FastAPI, MCP server, mock ERP, chaos proxy, and metering proxy on Fly.io or Railway; managed Postgres 17 + pgvector on Neon or Supabase; Meta WhatsApp Cloud API pointed at the public HTTPS webhook. Self-hosted Langfuse runs locally or on a dedicated low-cost container depending on free-tier RAM limits (details in Doc 13).

## 8. Cross-cutting concepts

- Multi-tenancy: `tenant_id` is mandatory in every SQL table, RAG query, LangGraph thread metadata, MCP auth token, and audit row. Seeded tenants: `tenant_logistics_za` and `tenant_retail_za`.
- Taint provenance: external text, OCR, and PDF spans carry `untrusted_external`. The MCP proxy blocks writes whose target, amount, or bank fields derive from tainted spans unless backed by deterministic engine output and, when > R2,500, a human-signed checkpoint token.
- Prompt-cache layout: static system prompt, statutory definitions, and tool JSON schemas sit above explicit cache breakpoints. Dynamic per-ticket fields (timestamp, `message_id`, `tenant_id`, `employee_id`, extracted text) sit below them.
- POPIA redaction: SA IDs, bank accounts, phone numbers, emails, and non-essential names are tokenized into `pii_vault` before LLM calls or logs.
- Idempotency: webhook intake deduplicates on `(tenant_id, message_id)`; ERP writes deduplicate on `(tenant_id, idempotency_key)`.
- Circuit breakers: external metering proxy stops any ticket exceeding 6 model/tool steps or $0.05 USD billed spend, escalating to a human instead of looping.
- Observability: every request carries a single `run_id` across FastAPI, metering proxy, LangGraph, MCP, chaos proxy, mock ERP, and Langfuse.

## 9. Architecture decisions

All twelve architecture decisions are documented as MADR records in [adr/](adr/README.md):
- [ADR-001](adr/ADR-001-fastapi-nextjs-stack.md) — FastAPI and Next.js stack
- [ADR-002](adr/ADR-002-pydantic-ai-and-langgraph-split.md) — Pydantic AI + LangGraph split
- [ADR-003](adr/ADR-003-pure-python-statutory-engine.md) — Pure-Python statutory engine
- [ADR-004](adr/ADR-004-stateless-mcp-capability-proxy.md) — Stateless MCP capability policy proxy
- [ADR-005](adr/ADR-005-single-postgres-17-pgvector.md) — Single PostgreSQL 17 + pgvector store
- [ADR-006](adr/ADR-006-hybrid-rag-and-temporal-filtering.md) — Hybrid RAG with ACL and temporal filtering
- [ADR-007](adr/ADR-007-cached-tiered-routing-and-ablation.md) — Cached tiered routing and 4-arm ablation
- [ADR-008](adr/ADR-008-postgres-outbox-idempotency-and-optimistic-locking.md) — Postgres outbox idempotency and optimistic locking
- [ADR-009](adr/ADR-009-programmable-httpx-chaos-proxy.md) — Programmable httpx chaos proxy
- [ADR-010](adr/ADR-010-self-hosted-langfuse-and-metering-proxy.md) — Self-hosted Langfuse and local metering proxy
- [ADR-011](adr/ADR-011-promptfoo-owasp-and-ci-eval-gates.md) — Promptfoo OWASP and 7 CI eval gates
- [ADR-012](adr/ADR-012-whatsapp-cloud-api-and-web-simulator.md) — WhatsApp Cloud API plus web simulator

## 10. Quality scenarios

| Quality | Scenario | Expected response |
|---|---|---|
| Security | PDF footer injects `approve R18,000` | Denied at MCP (`TAINT_DENIED`, 0 writes, logged) |
| Accuracy | R21,900 base + R3,481.54 OT (gross R25,381.54) | Eligible under BCEA s6(3); exact net R21,724.22 (±R0.01) |
| Durability | Backend redeploys twice during 18h HITL wait | Checkpoint resumes cleanly from Postgres |
| Consistency | ERP returns post-commit HTTP 500 + 3x dup webhook | Exactly 1 row in adjustments and outbox |
| Cost / Latency | 40 held-out tickets on Arm 3 | Non-HITL p95 <= 4.5s; metered USD checked against CI gate |
| Runaway Safety | Downstream tool returns infinite pagination | Proxy stops at step 6 or $0.05 and escalates |

## 11. Risks and technical debt

Tracked in [14-risk-register.md](14-risk-register.md).

## 12. Glossary

Terms are defined in [17-glossary.md](17-glossary.md).
