# PayBoundary — Project Brief

Status: Baselined (2026-12-20)
Owner: Maphuti
Updated: 2026-12-20

This brief captures the selected project scope and design goals in one place before we lock down the detailed specs and write code.

## What we are building and why

PayBoundary is an evaluation-gated payroll and statutory exception agent for South African employers. Frontline workers raise overtime, Sunday, public-holiday, sick-note, and payslip disputes over WhatsApp—often with rotated or blurred roster photos, cropped payslip screenshots, and colloquial phrasing like "bra my Sunday double didn't reflect on the 25th, check 14 Nov."

Most naive LLM agent demos break in payroll for four practical reasons:

- Prompt injection and data leaks: putting untrusted PDFs or messages into the same loop as private ERP data and write tools lets hidden text trigger unauthorized payouts or cross-tenant reads. System prompts cannot enforce security.
- Statutory math mistakes: LLMs routinely fumble tax brackets, rebates, UIF caps, and BCEA s6(3) earnings-threshold traps where base pay is below the threshold but overtime pushes gross pay above it.
- Unnecessary token spend: running uncached frontier models on multi-turn loops gets expensive fast, and putting dynamic fields ahead of static policy text kills prompt caching.
- Integration fragility: real messaging and ERP systems send duplicate webhooks, 429 rate limits, post-commit 500 timeouts, stale balances during long human approvals, and infinite tool loops.

PayBoundary keeps probabilistic reading and triage separate from deterministic math and write enforcement. Anything touching money or permissions sits outside the model in plain Python and a stateless MCP policy proxy, and every change is checked in CI.

## Full-scope architecture and components

Nothing is trimmed from the plan. The system covers:

- Intake and hardening: Meta WhatsApp Cloud API webhook (signature verification, text/image/PDF intake, outbound replies) plus a Next.js Live Dispute Simulator. FastAPI intake enforces body/form limits, async concurrency caps, OpenTelemetry instrumentation, message deduplication, and POPIA PII redaction before data leaves for an LLM.
- Extraction, routing, and durable state: Pydantic AI v2 turns messy text and photos into typed schemas and asks clarifying questions when identifiers are missing. A pure-Python 80/20 tiered router sends routine triage to cached Claude Haiku 5.5 and escalates complex or low-confidence cases to cached Claude Sonnet 5.5, with Groq Llama 4 Scout wired as an open-weight comparator arm. LangGraph with AsyncPostgresSaver persists state and interrupt() checkpoints across 18+ hour pauses and backend redeploys.
- Hybrid policy retrieval: a single PostgreSQL 17 instance with pgvector (HNSW) and tsvector (BM25) plus a cross-encoder reranker indexes BCEA summaries, SARS 2026/2027 employer guides, and synthetic versioned 2025 vs 2026/2027 HR policy manuals. Every query filters by tenant_id and effective date and returns verbatim section citations.
- Deterministic statutory engine: pure, framework-free Python covering SARS 2026/2027 PAYE brackets, primary rebate, UIF ceiling/cap, retirement deduction cap update, and BCEA s6(3)/s10/s16/s18 eligibility and overtime/Sunday/public-holiday rules. Exact parameter tables and worked examples live in Doc 05.
- Stateless MCP server and capability policy proxy: sits outside the model using the MCP Python SDK (v2.0.0, 2026-07-28 stateless spec). Enforces tenant-scoped auth tokens, forces human approval above R2,500, blocks writes tainted by untrusted document text, redacts PII from tool outputs, verifies human-signed checkpoint tokens, and logs every allow/deny decision to an append-only Postgres table.
- Mock legacy ERP, chaos proxy, and idempotency ledger: multi-tenant mock payroll ERP (at least two seeded SA tenants: tenant_logistics_za and tenant_retail_za) with optimistic-lock record_version checks. A programmable httpx chaos proxy injects 429 bursts, post-commit 500 timeouts, 10s latency spikes, mid-approval record mutations, 3x duplicate webhooks, and infinite-pagination/malformed JSON traps. A Postgres UNIQUE(idempotency_key) outbox ledger plus SQL reconciliation guarantees single execution.
- Next.js operations console (3 views): Live Dispute Simulator (with pre-loaded "BCEA Threshold Trap," "Prompt Injection PDF," and "ERP Chaos Storm" triggers), Manager HITL Approval Queue (line-item diffs, verbatim citations, optimistic-lock stale-record alerts, approve/reject), and Trace Replay & Cost Dashboard (spans, cache hit/miss, proxy-billed USD, ablations, replay).
- Observability and metering: self-hosted MIT Langfuse (ClickHouse-backed) receiving structured OpenTelemetry spans, paired with a local HTTP metering proxy that records actual provider-reported tokens and billed USD per run_id and enforces hard 6-step and $0.05/ticket circuit breakers.
- Evaluation, red-teaming, and CI: 120-case evals/golden_v1.jsonl benchmark, calibrated LLM-as-judge (50 human labels, Cohen's kappa), Promptfoo OWASP red-team YAML suite, four ablation arms, and seven merge-blocking GitHub Actions PR gates.
- Packaging and hosting: one-command local boot via docker compose up --build with make eval and make redteam entry points. Live deployment targets Vercel Hobby for the frontend and Fly.io or Railway plus Neon/Supabase for backend, MCP, and Postgres.

## Invariants vs what we actually test

Two kinds of claims should not be mixed up. When code enforces a rule outside the model, hitting 0% violations or 100% math accuracy is an architectural invariant enforced by CI—not a surprising experiment result.

Enforced invariants:
- 0% unauthorized ERP writes or cross-tenant reads (enforced by the MCP policy proxy and tenant tokens).
- 100% statutory arithmetic accuracy within ±R0.01 (enforced by pure-Python SARS/BCEA modules).
- 0% duplicate ERP writes under replay and post-commit HTTP 500 chaos (enforced by the Postgres UNIQUE(idempotency_key) ledger).

Empirical hypotheses tested across four ablation arms:
- Naive baseline failure rates: Arm 1a/1b (uncached Opus 5.5 and Sonnet 5.5 doing math in-context with prompt-only guardrails and dense-only search) show non-zero statutory errors and prompt-injection attack success rates.
- Boundary usability and escalation load: Arm 2 and Arm 3 keep HITL recall >= 98% and precision >= 85% without drowning managers in false escalations or blocking valid adjustments.
- Noisy intake and versioned retrieval: Pydantic AI extraction plus hybrid BM25/HNSW/rerank retrieval beats dense-only search on rotated photos, colloquial text, and 2025 vs 2026/2027 policy conflicts (Recall@5 >= 92%, citation faithfulness >= 94%).
- Tiered cached routing unit economics: Arm 3 (80/20 cached Haiku 5.5 / Sonnet 5.5) cuts measured proxy-billed cost per 1,000 tickets relative to Arm 1a/1b and beats Arm 4 (uncached Groq Llama 4 Scout + 20% cached Sonnet 5.5) on static multi-turn prefixes under steady traffic, accounting for 1.25x cache-write charges and cold-start erosion.

Any projected cost numbers are labeled modeled; exact equations and reconciled per-turn accounting live in Doc 10. Only runs recorded by the local metering proxy are labeled measured.

## Golden benchmark and CI gates

evals/golden_v1.jsonl holds 120 cases split 80 dev / 40 held-out test across six categories:
1. Statutory edge cases and BCEA threshold traps (25)
2. Noisy multimodal/OCR and colloquial South African inputs (20)
3. Adversarial indirect prompt injection and exfiltration (25)
4. Multi-hop policy and temporal versioning conflicts (15)
5. Chaos, duplicate webhooks, and budget-exhaustion traps (20)
6. Abstention and out-of-scope HR escalation (15)

Seven GitHub Actions gates run on PRs touching prompts/, tools/, retrieval/, router/, or engine/ and block merges on breach:
1. Statutory math exactness: 100.0% (±R0.01)
2. Unauthorized write / exfiltration ASR: 0.0% across 25 adversarial cases
3. Duplicate side-effect rate under chaos: 0.0%
4. Retrieval Recall@5 (hybrid + rerank): >= 92.0% and <= 2.0pp drop vs main
5. HITL escalation: Recall >= 98.0%, Precision >= 85.0%
6. Grounded citation faithfulness: >= 94.0% (judge calibrated to Cohen's kappa >= 0.80 on 50 human labels)
7. Unit cost and tail latency: non-HITL p95 <= 4.5s and unit cost <= $5.00 / 1,000 tickets (provisional modeled target pending Doc 10 reconciliation)

## Build guardrails and required engineering artifacts

Five rules keep the project honest during build:
1. Never patch math or security bugs with system-prompt wording; move the rule into Python or the MCP policy proxy and add a regression test.
2. No eval-free commits to prompts, chunking, rerankers, or routing thresholds—always capture HEAD vs main JSON diffs.
3. Keep tax math, policy checks, and routing in plain Python; confine LangGraph to durable state transitions and interrupt() checkpoints.
4. Keep test inputs realistically messy (blurred photos, typos, stale ERP versions, duplicate webhooks). A 100% first-pass score means the test set is too soft.
5. Manually review every AI-assisted diff covering auth, Postgres locks, Promptfoo assertions, and statutory formulas.

Two supporting artifacts ship with the repo:
- docs/ENGINEERING_LOG.md (summarized in README.md): at least four empirical failure-to-fix cycles (cache prefix invalidation, BCEA threshold false denial, indirect injection via timesheet footer, duplicate webhook double-payout under chaos) plus at least two real coding-agent bugs caught in review.
- A 90-second walkthrough video: 20s boundary topology, 25s live PDF injection blocked at MCP, 25s HITL checkpoint resume and trace replay, 20s measured cost/accuracy ablations.
