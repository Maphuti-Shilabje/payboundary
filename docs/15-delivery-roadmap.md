# 15 — Delivery Roadmap (Full Scope)

Status: Baselined (2026-12-20)
Owner: Maphuti
Upstream: [00-project-brief.md](00-project-brief.md), [02-software-requirements-spec.md](02-software-requirements-spec.md), [14-risk-register.md](14-risk-register.md)
Updated: 2026-12-20

This roadmap preserves the full, untrimmed scope across four sequential phases (targeted as 4–6 weeks solo depending on integration/Meta verification timing; see R-01). No phase begins until the documentation set is baselined.

## Phase dependencies

![PayBoundary Delivery Phase Dependencies](diagrams/15-delivery-roadmap-phases.png)

## Phase 1 — Vertical slice, deterministic core, and eval floor (Week 1)
Work items:
- Bootstrap monorepo (`backend/`, `mcp_server/`, `engine/`, `router/`, `metering_proxy/`, `chaos_proxy/`, `mock_erp/`, `web/`, `evals/`, `docker-compose.yml`).
- Build and 100% unit-test `engine/` for SARS 2026/2027 PAYE/UIF and BCEA s6(3)/s10/s16/s18 against Doc 05 worked examples.
- Seed Postgres 17 (+ pgvector) with `tenant_logistics_za` and `tenant_retail_za`.
- Stand up `metering_proxy/` (recording exact provider tokens/USD and 6-step / $0.05 breakers).
- Author first 60 golden cases (all 25 statutory edge cases + 15 adversarial PDFs + 20 mixed).
- Run Arm 1a/1b naive baseline so every later commit measures against a real floor.
- Kick off Meta WhatsApp Business app verification in parallel.

Definition of Done: `engine/` hits 100% branch coverage on worked examples; Arm 1 baseline numbers recorded via `metering_proxy/`; Postgres schema migrates cleanly.

## Phase 2 — Hybrid RAG, LangGraph durability, MCP boundary, and WhatsApp (Week 2)
Work items:
- Ingest BCEA, SARS 2026/2027 guides, and versioned 2025 vs 2026/2027 HR policy manuals into Postgres (`tsvector` + HNSW `m=16, ef_construction=64` + cross-encoder rerank + SQL ACL/date filter); log Recall@5 vs dense-only baseline.
- Implement Pydantic AI v2 typed extraction + missing-slot clarification + POPIA PII redactor (`pii_vault`).
- Implement LangGraph `AsyncPostgresSaver` durable state machine with `interrupt()` checkpoints.
- Build stateless MCP server (v2.0.0) + external capability policy proxy (tenant token check, R2,500 cap, taint denial, Ed25519 checkpoint token check, output scrubbing, append-only `mcp_audit_log`).
- Wire mock legacy payroll ERP with optimistic locking (`record_version` / ETag) and Postgres `UNIQUE(tenant_id, idempotency_key)` outbox ledger.
- Connect live Meta WhatsApp Cloud API webhook verification, HMAC check, and inbound/outbound handlers.

Definition of Done: indirect injection blocked with 0 ERP writes; HITL pause survives restart; Recall@5 logged vs dense-only baseline.

## Phase 3 — Chaos testing, red-teaming, tiered routing, and CI gates (Week 3)
Work items:
- Insert programmable `httpx` chaos proxy between MCP and mock ERP (429 bursts, post-commit 500s, 10s latency, mid-HITL 409 mutations, 3x dup webhooks, infinite pagination). Verify SQL reconciliation returns 0 rows.
- Complete all 120 golden cases in `evals/golden_v1.jsonl` (80 dev / 40 held-out).
- Run Promptfoo OWASP red-team YAML suite comparatively on Arm 1 vs Arm 3.
- Hand-grade 50 citation rows and calibrate LLM-as-judge (Cohen's kappa >= 0.80).
- Implement pure-Python 80/20 cached tiered router (Arm 3: Haiku 5.5 / Sonnet 5.5) + Arm 4 (Groq Llama 4 Scout), tune cache-prefix breakpoints, and run the 5-min 1.25x cache-write / traffic-density sweep.
- Enable all 7 blocking gates in GitHub Actions `ci-eval.yml`.

Definition of Done: 0% ASR, 0% duplicate writes, Recall@5 >= 92%, HITL recall >= 98% / precision >= 85%, judge kappa >= 0.80, 7 CI gates active and green on `main`.

## Phase 4 — Console, deployment, ablation report, and walkthrough (Week 4)
Work items:
- Ship 3-view Next.js 16.5.2 console: Live Dispute Simulator (3 pre-loaded triggers), Manager HITL Approval Queue (line-item diffs, verbatim citations, `409 Conflict` stale-record alerts), and Trace Replay & Cost Dashboard.
- Deploy frontend to Vercel Hobby, services to Fly.io/Railway, Postgres 17 + pgvector to Neon/Supabase, and connect live WhatsApp webhook.
- Verify clean-clone `docker compose up --build`, `make eval`, and `make redteam`.
- Publish measured 4-arm ablation table (updating Doc 10 provisional cost ceiling if needed) and `docs/ENGINEERING_LOG.md` (>= 4 failure-to-fix cycles + >= 2 caught coding-agent bugs).
- Record 90-second walkthrough video (20s boundary topology, 25s live PDF injection blocked at MCP, 25s HITL resume + trace replay, 20s measured ablation data).

Definition of Done: all 10 PRD capability areas live and reproducible, clean-clone verified, `docs/ENGINEERING_LOG.md` and 90s video published.

## Kill-criteria checkpoints (checked at the end of every phase)

Stop feature work and fix immediately if any of these appear:
1. Math or security defect patched inside a system prompt instead of Python or the MCP proxy.
2. Prompt, chunking, reranker, or routing edit committed without a before/after JSON eval diff.
3. Tax rules, policy checks, or retry loops leaking into opaque LangGraph/LangChain callbacks.
4. Test fixtures sanitized to clean JSON (no blurred photos, typos, stale versions, or chaos).
5. Unreviewed coding-agent diff merged into auth, locks, Promptfoo assertions, or statutory math.
