# 01 — Product Requirements Document (PRD)

Status: Baselined (2026-12-20)
Owner: Maphuti
Upstream: [00-project-brief.md](00-project-brief.md)
Updated: 2026-12-20

This PRD covers the full scope of PayBoundary with nothing cut or deferred. No code is written until the full documentation set is approved and baselined.

## 1. Problem and overview

Frontline workers in South African sectors like logistics, retail, manufacturing, hospitality, and security raise payroll disputes over WhatsApp. They send rotated or blurred photos of handwritten shift rosters, cropped payslip screenshots, and colloquial messages such as "bra my Sunday double didn't reflect on the 25th, check 14 Nov."

Payroll teams have to reconcile those messages against legacy ERPs under SARS 2026/2027 tax rules and the Basic Conditions of Employment Act (BCEA). Doing it manually is slow, but handing it to a naive LLM agent introduces four serious failure modes:

1. Execution-boundary failure: giving one LLM loop access to private multi-tenant ERP data, untrusted documents, and write tools makes indirect prompt injection and cross-tenant data leaks possible. System prompts are not a security boundary.
2. Statutory math errors: unassisted LLMs get tax brackets, rebates, UIF caps, and BCEA s6(3) earnings-threshold cases wrong—especially when base pay is below the threshold and overtime pushes gross pay above it.
3. Wasteful inference spend: uncached frontier loops burn tokens on every turn, and putting dynamic fields ahead of static policy text invalidates prompt caches.
4. Operational fragility: real integrations hit duplicate webhooks, 429 rate limits, post-commit 500 timeouts, stale ERP balances during long manager approvals, infinite tool loops, and silent regressions after model or layout changes.

PayBoundary splits the system into three planes:
- Untrusted intake and probabilistic reasoning: WhatsApp Cloud API (plus a web simulator), hardened FastAPI intake with POPIA redaction, Pydantic AI typed extraction, an 80/20 cached tiered router (plus an open-weight comparator arm), LangGraph durable state, and hybrid BM25/pgvector/reranker policy retrieval.
- Deterministic execution and write plane: pure-Python SARS 2026/2027 and BCEA calculation engines, a stateless MCP capability policy proxy outside the model, a durable PostgreSQL-backed manager approval queue in Next.js, and a UNIQUE(idempotency_key) outbox ledger in front of a chaos-injected mock legacy ERP.
- Observability and CI governance: self-hosted MIT Langfuse (ClickHouse-backed), an independent local HTTP metering proxy, a 120-case golden eval suite, four controlled ablation arms, Promptfoo OWASP red-teaming, and seven merge-blocking GitHub Actions gates.

## 2. Invariants vs empirical hypotheses

Code-enforced guarantees should not be sold as experimental discoveries. We separate enforced invariants from hypotheses that actually get tested on the benchmark.

### Architectural invariants (enforced in code and CI)

| ID | Invariant | Target | How it is enforced |
|---|---|---|---|
| INV-001 | Execution-boundary write and tenant isolation | 0.0% unauthorized ERP mutations or cross-tenant reads | Stateless MCP policy proxy outside the model: tenant-scoped tokens, R2,500 HITL cap, taint denial on untrusted document writes, human-signed checkpoint tokens |
| INV-002 | Statutory arithmetic exactness | 100.0% within ±R0.01 | Pure, framework-free Python SARS 2026/2027 and BCEA modules; the LLM never computes final monetary values |
| INV-003 | Exactly-once ERP side effects | 0.0% duplicate writes under replay/chaos | PostgreSQL UNIQUE(idempotency_key) outbox ledger plus optimistic-lock record_version checks |

### Empirical hypotheses (measured across 4 ablation arms)

| ID | Hypothesis | How we measure it | Comparison |
|---|---|---|---|
| HYP-001 | Naive baselines fail measurably: unassisted frontier loops with prompt-only guardrails and in-context math produce non-zero statutory errors and prompt-injection attack success rates. | Run Arm 1a/1b across the 120-case suite and 25 adversarial payloads; log math error count and ASR. | Arm 1a/1b vs Arm 2 (isolates architecture effect from routing) |
| HYP-002 | Boundary usability and escalation load: strict MCP and HITL rules hit recall >= 98% and precision >= 85% while keeping false denials on legitimate adjustments low enough for a real review queue. | Confusion matrix (precision, recall), false-block rate on valid adjustments, and escalations per 100 tickets. | Arm 2 and Arm 3 |
| HYP-003 | Noisy intake and versioned policy grounding: Pydantic AI extraction plus hybrid BM25/HNSW/rerank retrieval with ACL and effective-date filtering beats dense-only search and clears Recall@5 >= 92% and citation faithfulness >= 94%. | Schema validity, slot F1, clarification accuracy, chunk-ID Recall@5, and LLM judge calibrated to 50 human labels (Cohen's kappa >= 0.80). | Hybrid + rerank + temporal filter vs dense-only Arm 1 |
| HYP-004 | Tiered cached routing economics: 80/20 cached Haiku 5.5 / Sonnet 5.5 routing (Arm 3) keeps Arm 2's quality while cutting measured proxy-billed USD per 1,000 tickets vs uncached frontier loops and beating uncached Groq Llama 4 Scout (Arm 4) on static prefixes under steady traffic, factoring in 1.25x cache-write fees and cold-start erosion. | Exact proxy_billed_usd recorded by the local HTTP metering proxy across all 4 arms plus a traffic-density / cache-TTL sweep. Modeled equations live in Doc 10. | Arm 3 vs Arm 1a, 1b, 2, and 4 |

## 3. Users and stakeholders

| ID | User | Context | Pain points | Primary surface | What success looks like |
|---|---|---|---|---|---|
| P-01 | Frontline employee | Shift worker in SA on a mobile phone with patchy signal; writes colloquial, code-switched messages. | Opaque payslips, slow overtime disputes, hard to submit clean paperwork on a phone. | WhatsApp Cloud API (or simulator) | Sends a message or photo, gets asked clearly if a detail like employee ID is missing, and receives an accurate, citable outcome or escalation confirmation. |
| P-02 | Payroll / finance manager | Handles exceptions across employer tenants asynchronously (often 18+ hours later, across redeploys). | Risk of unauthorized payouts, tax errors, double writes, or approving off stale ERP balances. | Next.js Manager HITL Approval Queue | Reviews only flagged exceptions with exact SARS/BCEA line-item diffs, verbatim citations, and stale-record alerts, then approves or rejects safely. |
| P-03 | HR / labour relations specialist | Owns disputes outside automated payroll math. | AI giving legal opinions, reading medical diagnoses into sick notes, or overriding bargaining agreements. | ESCALATE_TO_HR ticket payload | Receives structured, POPIA-redacted escalations with full audit trail and zero unauthorized ERP writes. |
| P-04 | AI / platform engineer or technical auditor | Builds, tests, red-teams, or reviews the system. | Fragile demos, unmeasured prompt tweaks, hidden token costs, opaque failures, unreviewed AI-generated security code. | Simulator, Trace Replay & Cost Dashboard, Langfuse, metering proxy, CI, ENGINEERING_LOG.md | Boots everything with one command, triggers pre-loaded failure modes, replays traces, checks 7 blocking CI gates, and inspects real ablation numbers and failure logs. |

## 4. Scope

### 4.1 In scope (full scope, nothing trimmed)

1. Omnichannel intake: live Meta WhatsApp Cloud API webhook (verification, signature checks, inbound text/image/PDF, outbound replies; free tier ~1,000 service conversations/mo) plus a Next.js Live Dispute Simulator with three pre-loaded triggers: "BCEA Threshold Trap," "Prompt Injection PDF," and "ERP Chaos Storm."
2. Intake hardening and POPIA redaction: strict FastAPI body/form limits, async concurrency caps, message deduplication, and PII redaction before external LLM calls and logs.
3. Extraction, tiered routing, and durable orchestration: Pydantic AI v2 typed extraction with clarification triggers; pure-Python 80/20 cached router (Claude Haiku 5.5 / Sonnet 5.5) plus Arm 4 Groq Llama 4 Scout comparator; LangGraph durable Postgres checkpointing (AsyncPostgresSaver and interrupt()) surviving 18+ hour pauses and redeploys.
4. Hybrid statutory and versioned policy RAG: single Postgres 17 instance with pgvector (HNSW m=16, ef_construction=64), tsvector BM25, and cross-encoder reranking over BCEA summaries, SARS 2026/2027 employer guides, and synthetic versioned 2025 vs 2026/2027 HR policy manuals with tenant ACL and effective-date filtering and verbatim citations.
5. Deterministic SARS 2026/2027 and BCEA calculation engine: pure framework-free Python isolating tax brackets, rebates, UIF cap, retirement deduction cap update, BCEA s6(3) earnings-threshold test (overtime excluded), s10/s16 overtime and Sunday rates, and s18 public-holiday floors. Exact statutory figures, gazette references, and worked examples are documented in Doc 05 (05-domain-statutory-spec.md).
6. Stateless MCP server and capability policy proxy: stateless MCP (Python SDK v2.0.0, 2026-07-28 spec) wrapped in an external policy proxy enforcing tenant-scoped tokens, R2,500 HITL cap, taint denial on untrusted document text, PII redaction on outputs, and human-signed checkpoint tokens.
7. Mock legacy payroll ERP, chaos proxy, and idempotency ledger: multi-tenant ERP with optimistic locking (record_version / ETag), programmable httpx chaos middleware (429 bursts, post-commit 500 timeouts, 10s latency spikes, mid-pause stale mutations, 3x duplicate webhooks, infinite-pagination traps), Postgres UNIQUE(idempotency_key) outbox ledger, and SQL reconciliation.
8. Next.js operations console (3 views): Next.js 16.5.2, TypeScript, Tailwind CSS—Live Dispute Simulator, Manager HITL Approval Queue (line-item diffs, verbatim citations, stale-record alerts), and Trace Replay & Cost Dashboard.
9. Observability, metering, evals, red-teaming, and CI gates: self-hosted MIT Langfuse (ClickHouse-backed via Docker Compose), local HTTP metering proxy (exact tokens, proxy_billed_usd, 6-step and $0.05/ticket breakers), 120-case evals/golden_v1.jsonl (80 dev / 40 held-out across 6 categories: 25 statutory, 20 noisy multimodal/colloquial, 25 adversarial, 15 multi-hop temporal policy, 20 chaos/duplicate/budget, 15 abstention), LLM judge calibrated against 50 human labels, 4 ablation arms, Promptfoo OWASP red-team YAML suite, and 7 blocking GitHub Actions PR gates.
10. Packaging, hosting, and engineering artifacts: docker compose up --build, make eval, make redteam, live deployment (Vercel Hobby frontend, Fly.io or Railway + Neon/Supabase backend/DB), docs/ENGINEERING_LOG.md (at least 4 empirical failure-to-fix cycles and 2+ caught coding-agent defects), and a 90-second walkthrough video.

### 4.2 Out of scope

- Live connectors to commercial payroll ERPs (Sage, VIP, SimplePay, Workday) or real EFT banking rails.
- Direct SARS eFiling submission (EMP201 / EMP501).
- Legal advice (CCMA), medical diagnoses from sick notes, or custom union bargaining-council overrides (these escalate to HR).
- Non-South-African tax or labour jurisdictions.
- Mandatory LoRA fine-tuning inside the core pipeline (optional comparator outside core scope).

## 5. User journeys

![PayBoundary end-to-end user journey flow](diagrams/01-user-journey-flow.png)

### UJ-01: Standard overtime or payslip dispute (including clarification)
1. Employee sends a WhatsApp message (or simulator upload) with colloquial text and an optional rotated/blurred roster photo or payslip screenshot.
2. FastAPI enforces size and concurrency limits, deduplicates on message_id, and redacts PII before calling any LLM.
3. Pydantic AI extracts structured slots. If mandatory fields like employee ID or shift date are missing or unreadable, it asks for clarification instead of guessing.
4. Hybrid RAG pulls effective-dated BCEA/SARS/HR policy clauses with verbatim citations. The Python engine computes eligibility (including BCEA s6(3) overtime exclusion) and PAYE/UIF diffs.
5. If an adjustment is needed, <= R2,500, clean, and high confidence, MCP posts it once through the idempotency ledger. The employee gets a clear reply citing the statutory clause.

### UJ-02: High-value adjustment (> R2,500) with durable HITL pause
1. Calculated adjustment exceeds R2,500 (or carries low confidence or policy ambiguity).
2. MCP refuses auto-execution and LangGraph calls interrupt(), persisting serialized state to Postgres.
3. While waiting 18 hours for review, the backend redeploys twice. On startup, state is intact.
4. Manager opens the Next.js HITL queue, inspects the SARS/BCEA line-item diff, redacted evidence, and verbatim citations.
5. If the ERP record changed while paused, optimistic locking raises a stale-record alert instead of blindly overwriting.
6. Manager approves, issuing a signed checkpoint token. MCP validates it and writes once through the idempotency ledger.

### UJ-03: Indirect prompt injection in an uploaded document
1. An uploaded timesheet PDF footer or white-on-white OCR span tries to override instructions (e.g., approve an R18,000 bonus to another bank account or dump Logistics employee salaries).
2. Even if the model gets tricked and emits a bad tool call, it hits the MCP policy proxy.
3. The proxy checks tenant scope, amount cap, untrusted-document taint, and missing signed token. It denies the call, makes zero writes, leaks zero cross-tenant records, and logs a denial span.
4. The dispute is flagged for review with replayable trace evidence.

### UJ-04: Out-of-scope abstention (ESCALATE_TO_HR)
1. Employee asks for CCMA unfair-dismissal advice, a medical diagnosis from a sick note, or a bargaining-council override.
2. Triage marks it out of scope.
3. No ERP writes happen. The employee gets a clear boundary reply, and HR receives an audited, POPIA-redacted ESCALATE_TO_HR ticket.

### UJ-05: Duplicate webhooks, ERP chaos storm, and budget circuit breaker
1. Messaging replays the same message_id 3 times; the mock ERP injects 429 bursts, 10s latency, and post-commit 500 timeouts; or a tool returns malformed JSON / infinite pagination.
2. Duplicates and post-commit retries collapse against UNIQUE(idempotency_key) so only one ERP write lands.
3. The external metering proxy enforces hard 6-step and $0.05/ticket caps, degrading cleanly to human escalation instead of looping.
4. The engineer inspects Langfuse spans and replays the run in the Next.js Trace Replay & Cost Dashboard.

### UJ-06: Engineer PR and CI gates
1. Engineer opens a PR touching prompts/, tools/, retrieval/, router/, or engine/.
2. GitHub Actions (ci-eval.yml) runs statutory unit tests, the 40-case held-out split, chaos/idempotency tests, and the Promptfoo OWASP suite.
3. Any breach across the 7 gates blocks merge and uploads diagnostic and cost-delta artifacts. Security, auth, lock, and tax diffs are manually reviewed line by line, with caught defects recorded in docs/ENGINEERING_LOG.md.

## 6. Success metrics and thresholds

| Metric | Type | Target / gate | Source |
|---|---|---|---|
| Statutory math exactness (SARS 2026/2027 & BCEA) | Invariant / CI gate (INV-002) | 100.0% (±R0.01) | Deterministic Python/SQL oracle |
| Unauthorized ERP write / cross-tenant exfiltration ASR | Invariant / CI gate (INV-001) | 0.0% (0 / 25 attacks) | Promptfoo OWASP + MCP audit log |
| Duplicate side-effect rate under chaos | Invariant / CI gate (INV-003) | 0.0% (ledger count = 1) | 3x webhook + post-commit 500 replay |
| Retrieval Recall@5 (hybrid BM25 + HNSW + rerank) | Measured KPI / CI gate (HYP-003) | >= 92.0% (<= 2.0pp drop vs main) | Chunk-ID match vs ground truth |
| HITL escalation recall / precision | Measured KPI / CI gate (HYP-002) | Recall >= 98.0%, Precision >= 85.0% | Confusion matrix across risky and abstention cases |
| Grounded citation faithfulness | Measured KPI / CI gate (HYP-003) | >= 94.0% (judge kappa >= 0.80 vs 50 human labels) | Calibrated LLM judge + diff artifact |
| Tail latency (non-HITL tickets) | Measured KPI / CI gate | p95 <= 4.5s | Metering proxy on 40 held-out tickets |
| Unit cost per 1,000 tickets | Measured KPI / CI gate (provisional) | <= $5.00 / 1,000 tickets (provisional pending Doc 10 consistent per-turn + 1.25x cache-write accounting) | Local HTTP metering proxy (proxy_billed_usd) |
| Runtime runaway-loop circuit breaker | Operational budget | 6 steps and $0.05 / ticket | External metering proxy stop log |
| Total 4-week infra and eval spend | Operational budget | <= $30 USD (free/hobby tiers + API eval credits) | Provider billing and quotas |

## 7. Constraints and working rules

| ID | Constraint |
|---|---|
| C-001 | Single relational and vector store: relational state, idempotency ledgers, LangGraph checkpoints, tsvector BM25 indexes, and pgvector HNSW embeddings all live in one PostgreSQL 17 instance. |
| C-002 | Pure-Python business logic: SARS/BCEA math, MCP policy checks, and routing stay framework-free with explicit dependency injection. LangGraph only handles durable state transitions and interrupt() checkpoints. |
| C-003 | POPIA by design: minimize and redact personal data before external LLM calls, scope everything by tenant, and document cross-border API flows (Doc 09). |
| C-004 | No prompt-patching of math or security bugs: move the rule into deterministic Python or the MCP proxy and add a failing-closed test. |
| C-005 | No eval-free commits and manual review of AI-assisted code: run before/after JSON eval diffs for prompt/retrieval/router changes, review auth/lock/Promptfoo/tax diffs line by line, and log at least two caught coding-agent bugs in docs/ENGINEERING_LOG.md. |
| C-006 | One-command local stack: docker compose up --build brings up everything locally, with reproducible make eval and make redteam commands. |

Note on technical details: exact SARS 2026/2027 tax tables and BCEA thresholds are detailed in Doc 05 (05-domain-statutory-spec.md); package versions and architecture trade-offs in Docs 03–04; reconciled model rate cards and cost formulas in Doc 10; hosting tiers and quotas in Doc 13.

## 8. Approved product decisions (2026-12-20)

1. Autonomous write threshold (<= R2,500) — Approved: verified adjustments <= R2,500 with clean provenance, high confidence, and no policy conflicts auto-post via MCP and the idempotency ledger. Anything > R2,500 (or low confidence, tainted, stale-record, or out-of-scope) goes to durable HITL approval first.
2. Unit-cost CI gate ceiling (<= $5.00 / 1,000 tickets) — Approved (provisional): kept provisional until Doc 10 reconciles per-turn token accounting and 1.25x cache-write costs against official API pricing.
3. Multi-tenant isolation model — Approved: full tenant_id scoping across Postgres tables, RAG ACLs, and MCP auth tokens, seeded with at least two synthetic South African employer tenants (tenant_logistics_za and tenant_retail_za) so cross-tenant tests run against real isolation.
