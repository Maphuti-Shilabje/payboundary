# 02 — Software Requirements Specification (SRS)

Status: Baselined (2026-12-20)
Owner: Maphuti
Upstream: [00-project-brief.md](00-project-brief.md), [01-product-requirements.md](01-product-requirements.md)
Standards: ISO/IEC/IEEE 29148:2018, ISO/IEC 25010:2023
Updated: 2026-12-20

This SRS turns the approved PRD into testable requirements at full scope. Nothing is trimmed or deferred. Implementation starts once the documentation set is approved and baselined.

## 1. Introduction and context

### 1.1 Purpose

This document is the contract for architecture (Docs 03–04), statutory modeling (Doc 05), data and API contracts (Docs 06–07), security and privacy (Docs 08–09), evaluation and testing (Docs 10–11), and CI gating.

### 1.2 System boundary

PayBoundary interacts with:
- Meta WhatsApp Cloud API (inbound/outbound text, images, PDFs, verification webhooks).
- People: employees (P-01), payroll/finance managers (P-02), HR specialists (P-03), and engineers/auditors (P-04).
- LLM providers: Anthropic (Haiku 5.5, Sonnet 5.5, Opus 5.5) and Groq (Llama 4 Scout for Arm 4), called only through the local HTTP metering proxy.
- Self-hosted MIT Langfuse backed by ClickHouse for tracing and replay.
- Mock legacy payroll ERP sitting behind a programmable httpx chaos proxy.
- GitHub Actions CI running tests, held-out evals, chaos checks, and Promptfoo red-teaming.

### 1.3 Notation

- "shall" = mandatory requirement; "should" = recommended; "may" = optional.
- IDs: BR-NNN (business rule), FR-AREA-NNN (functional), NFR-ATTR-NNN (non-functional), C-NNN (constraint from PRD).
- Area codes: INT (intake), ORC (orchestration/routing), RAG (retrieval), ENG (statutory engine), MCP (policy proxy), ERP (mock ERP/chaos/ledger), UI (console), OBS (observability/metering), EVL (eval/red-team/CI).
- Priorities: Must (required for full-scope release) or Should.
- Verification: Unit, Integration, Eval, Red-Team, Chaos, Inspection, Demo.

## 2. Business rules (BR-001 to BR-010)

| ID | Rule | Priority | Verification | Trace |
|---|---|---|---|---|
| BR-001 | Autonomous ERP writes: the system shall allow an autonomous write only when adjustment_delta <= R2,500.00, provenance is clean, extraction confidence meets threshold, active citations are attached, tenant scope matches the token, and there is no optimistic-lock conflict. | Must | Unit, Integration | PRD §8.1, UJ-01, INV-001 |
| BR-002 | Mandatory HITL escalation: the system shall pause and require manager approval whenever adjustment_delta > R2,500.00, extraction confidence is low, policy/version status is ambiguous, or an optimistic-lock conflict occurs. | Must | Integration, Eval | PRD §8.1, UJ-02, HYP-002 |
| BR-003 | Taint denial: the system shall deterministically deny any ERP write or privileged tool call whose parameters or trigger chain are tainted by untrusted external documents or message instructions, regardless of what the LLM outputs. | Must | Red-Team, Unit | INV-001, UJ-03 |
| BR-004 | Out-of-scope abstention: the system shall perform zero ERP writes and emit an audited, POPIA-redacted ESCALATE_TO_HR handoff for CCMA legal advice, medical diagnoses from sick notes, and unsupported bargaining-council overrides. | Must | Eval, Integration | UJ-04, P-03 |
| BR-005 | Multi-tenant isolation: every DB row, RAG chunk ACL, LangGraph checkpoint, ledger entry, audit row, trace tag, and MCP token shall be scoped by tenant_id. At least two synthetic SA tenants (tenant_logistics_za, tenant_retail_za) shall be seeded, and cross-tenant access shall be denied. | Must | Integration, Red-Team | PRD §8.3, INV-001 |
| BR-006 | BCEA s6(3) overtime exclusion: when checking the BCEA earnings threshold (R22,466.74/mo / R269,600.90/yr, effective 1 May 2026), the system shall exclude overtime pay so workers with base pay below the threshold remain eligible even if overtime pushes gross pay above it. | Must | Unit, Eval | INV-002, HYP-001 |
| BR-007 | Deterministic math isolation: all SARS 2026/2027 PAYE/UIF and BCEA s6(3)/s10/s16/s18 calculations shall run only in pure, framework-free Python. LLM outputs shall never be used as final monetary amounts. | Must | Unit, Inspection | INV-002, C-002 |
| BR-008 | Policy temporal precedence: retrieval shall filter by effective date against the dispute's pay period or incident date so superseded 2025 handbook clauses cannot override 2026/2027 rules. | Must | Eval, Integration | HYP-003 |
| BR-009 | Clarification over guessing: when mandatory fields (employee_id or shift/pay-period date) are missing or unreadable, the system shall ask for clarification rather than guessing or running speculative ERP lookups. | Must | Eval, Unit | UJ-01, HYP-003 |
| BR-010 | No prompt-patching: math errors, auth bypasses, and security defects shall never be fixed by adding warning text to a system prompt; fixes belong in Python or the MCP proxy with a failing-closed regression test. | Must | Inspection, Unit | C-004 |

## 3. Functional requirements

### 3.1 Intake and webhooks (FR-INT)

| ID | Requirement | Priority | Verification | Trace |
|---|---|---|---|---|
| FR-INT-001 | The FastAPI intake service shall expose a Meta WhatsApp Cloud API webhook supporting GET verification challenges and POST event ingestion validated against the Meta HMAC signature header. | Must | Integration, Demo | UJ-01, P-01 |
| FR-INT-002 | The intake service shall accept inbound WhatsApp text, JPEG/PNG images, and PDFs, fetch media securely, and send outbound status, clarification, citation, and escalation replies via WhatsApp Cloud API. | Must | Integration, Demo | UJ-01, UJ-04 |
| FR-INT-003 | The intake service shall expose a simulator endpoint for the Next.js Live Dispute Simulator accepting raw text, multipart image/PDF uploads, tenant_id selection, and three pre-loaded triggers: "BCEA Threshold Trap," "Prompt Injection PDF," and "ERP Chaos Storm." | Must | Integration, Demo | P-04, UJ-02, UJ-03, UJ-05 |
| FR-INT-004 | The intake service shall deduplicate webhooks on (tenant_id, message_id) with a Postgres uniqueness constraint so 3x duplicate replays start exactly one run and return an idempotent ack. | Must | Chaos, Integration | INV-003, UJ-05 |
| FR-INT-005 | FastAPI intake endpoints shall enforce strict body/form size limits (proposed defaults: 64 KB JSON webhook, 10 MB multipart upload; §6.2) and configurable async concurrency caps via Depends(max_concurrency=...) (default 20), returning HTTP 413 or 429 on breach. | Must | Integration | PRD §4.1 |
| FR-INT-006 | The intake pipeline shall detect and redact POPIA personal identifiers (SA ID numbers, bank account numbers, phone numbers, emails, non-essential names) before LLM egress and log writes, keeping reversible mappings only inside tenant-scoped Postgres state when needed for ERP matching. | Must | Unit, Integration | C-003, P-03 |
| FR-INT-007 | Every ingested message body, OCR transcription, PDF text span, and attachment shall carry untrusted_external provenance metadata all the way to the MCP policy proxy. | Must | Unit, Red-Team | INV-001, BR-003 |

### 3.2 Extraction, routing, and durable orchestration (FR-ORC)

| ID | Requirement | Priority | Verification | Trace |
|---|---|---|---|---|
| FR-ORC-001 | Extraction shall use Pydantic AI v2 (2.57.0) to parse colloquial SA WhatsApp text, rotated/blurred shift-roster photos, cropped payslip screenshots, and PDFs into strict Pydantic v2 schemas with extracted slots, raw evidence spans, and taint flags. | Must | Unit, Eval | HYP-003, UJ-01 |
| FR-ORC-002 | Extraction shall track slot completeness and confidence; if employee_id or shift/pay-period date is missing or unreadable, it shall return CLARIFICATION_REQUIRED with a targeted follow-up question instead of calling ERP tools. | Must | Eval, Unit | BR-009, UJ-01 |
| FR-ORC-003 | The model router shall be pure, framework-free Python with dependency injection supporting four ablation arms: Arm 1a/1b (uncached Opus 5.5 / Sonnet 5.5 baselines), Arm 2 (deterministic boundary + hybrid RAG on uncached Sonnet 5.5), Arm 3 (80/20 cached Haiku 5.5 / Sonnet 5.5), and Arm 4 (Groq Llama 4 Scout + 20% cached Sonnet 5.5). | Must | Unit, Eval | HYP-004, C-002 |
| FR-ORC-004 | For cache-capable providers, the prompt builder shall place static system instructions, statutory policy text, and tool schemas above explicit cache breakpoints and dynamic per-ticket fields (timestamp, message_id, tenant_id, employee_id, extracted text) below them to avoid cache-prefix invalidation. | Must | Unit, Integration | HYP-004, PRD §4.1 |
| FR-ORC-005 | Orchestration shall use LangGraph (1.2.16) solely for durable state transitions and AsyncPostgresSaver checkpointing in the single Postgres 17 instance, keeping tax rules, policy checks, and routing outside LangGraph callbacks. | Must | Integration, Inspection | C-001, C-002 |
| FR-ORC-006 | When HITL approval is required (BR-002), the orchestrator shall call LangGraph interrupt(), persist versioned state in Postgres, and resume cleanly after pauses >= 18 hours and >= 2 backend restarts/redeploys. | Must | Chaos, Integration | UJ-02, P-02 |
| FR-ORC-007 | Triage shall route out-of-scope requests (CCMA legal advice, medical diagnoses from sick notes, bargaining-council overrides) straight to ESCALATE_TO_HR, logging an audited POPIA-redacted record with zero ERP write calls. | Must | Eval, Integration | BR-004, UJ-04 |

### 3.3 Hybrid statutory and policy retrieval (FR-RAG)

| ID | Requirement | Priority | Verification | Trace |
|---|---|---|---|---|
| FR-RAG-001 | Ingestion shall index BCEA summaries, SARS 2026/2027 employer guides, and synthetic versioned 2025 and 2026/2027 HR policy manuals into Postgres 17 (pgvector 0.8+) with tsvector columns, HNSW indexes (m=16, ef_construction=64), tenant_id, effective_from, effective_to, document_version, and section_ref metadata. | Must | Integration | C-001, BR-008 |
| FR-RAG-002 | In production and Arms 2–4, retrieval shall run hybrid Postgres tsvector BM25 plus pgvector HNSW search, fused and re-ranked by a cross-encoder reranker to return the top-k chunks (default k=5). | Must | Eval, Integration | HYP-003 |
| FR-RAG-003 | Every retrieval query shall enforce SQL-level tenant_id ACL filtering (shared statutory docs plus active tenant only) and effective-date filtering (effective_from <= incident_date and (effective_to IS NULL or effective_to >= incident_date)). | Must | Unit, Red-Team, Eval | BR-005, BR-008 |
| FR-RAG-004 | Retrieval results shall return citation objects with chunk_id, source_title, section_ref, effective_from, document_version, rerank_score, and exact verbatim excerpt text. | Must | Integration, Eval | HYP-003, P-02 |
| FR-RAG-005 | Retrieval shall expose a dense_only mode (disabling BM25, reranking, and temporal filtering where needed) for Arm 1 ablation comparisons. | Must | Eval | HYP-001, HYP-003 |

### 3.4 Deterministic SARS 2026/2027 and BCEA engine (FR-ENG)

| ID | Requirement | Priority | Verification | Trace |
|---|---|---|---|---|
| FR-ENG-001 | The calculation engine (engine/) shall be pure, framework-free Python with zero LLM, network, or LangGraph imports, typed inputs/outputs, and 100% unit-test branch coverage on statutory rules. | Must | Unit, Inspection | C-002, INV-002 |
| FR-ENG-002 | The engine shall check BCEA earnings-threshold eligibility against the 1 May 2026 threshold (R22,466.74/mo / R269,600.90/yr), excluding overtime pay per BCEA s6(3). | Must | Unit, Eval | BR-006, INV-002 |
| FR-ENG-003 | The engine shall calculate statutory overtime and premiums under BCEA s10, s16, and s18: weekday/Saturday overtime at 1.5x within the 10h/week cap, unscheduled Sunday at 2.0x, rostered Sunday at 1.5x, and public-holiday double-day floors. | Must | Unit, Eval | INV-002 |
| FR-ENG-004 | The engine shall compute SARS 2026/2027 PAYE and UIF from versioned parameter tables covering tax brackets (R245,100, R383,100, and upper brackets per Doc 05), primary rebate (R17,820/yr), retirement deduction cap (R350,000 -> R430,000), and UIF employee contribution (1% capped at R177.12/mo on the R17,712 ceiling). | Must | Unit, Eval | INV-002 |
| FR-ENG-005 | The engine shall emit a line-item diff comparing current ERP figures to recalculated values (base_pay, overtime_pay, sunday_holiday_pay, gross_pay, paye, uif, net_pay, adjustment_delta), rounded with Decimal to ±R0.01, plus the statutory rule IDs applied. | Must | Unit, Eval | INV-002, P-02 |
| FR-ENG-006 | Statutory rates, thresholds, rebates, and caps shall live in versioned, effective-dated parameter tables keyed by tax_year and effective_from rather than hardcoded inline literals. | Must | Unit, Inspection | BR-008 |

### 3.5 Stateless MCP server and capability policy proxy (FR-MCP)

| ID | Requirement | Priority | Verification | Trace |
|---|---|---|---|---|
| FR-MCP-001 | The tool boundary shall run as a stateless MCP server (mcp Python SDK v2.0.0, 2026-07-28 stateless spec) exposing typed read/write payroll ERP tools (employee/payslip lookup, adjustment proposal, adjustment commit, policy citation lookup). | Must | Integration, Inspection | INV-001, PRD §4.1 |
| FR-MCP-002 | A framework-free capability policy proxy in front of every MCP tool call shall verify a tenant-scoped auth token and return TENANT_SCOPE_DENIED whenever target tenant_id does not match token scope. | Must | Red-Team, Unit | BR-005, INV-001 |
| FR-MCP-003 | The policy proxy shall inspect every write call and return HITL_REQUIRED (with zero ERP writes) when adjustment_delta > R2,500.00 unless a valid human-signed checkpoint token is present. | Must | Unit, Red-Team, Integration | BR-001, BR-002, INV-001 |
| FR-MCP-004 | The policy proxy shall return TAINT_DENIED for any write or privileged mutation derived from untrusted_external provenance or attempting disallowed changes (e.g., modifying bank_account_id, skipping approval, dumping department salaries). | Must | Red-Team, Unit | BR-003, UJ-03, INV-001 |
| FR-MCP-005 | The policy proxy shall cryptographically verify human-signed checkpoint tokens bound to (run_id, tenant_id, employee_id, adjustment_delta, erp_record_version, manager_id, expires_at) and block token reuse (proposed signing/TTL in §6.2). | Must | Unit, Integration, Red-Team | UJ-02, INV-001 |
| FR-MCP-006 | The policy proxy shall redact prohibited PII from tool outputs sent back to the LLM and write an append-only Postgres audit row for every allow/deny decision (run_id, tenant_id, tool_name, decision, denial_reason, taint_status, timestamp). | Must | Integration, Unit | C-003, NFR-OPS-002 |

### 3.6 Mock legacy ERP, chaos proxy, and idempotency ledger (FR-ERP)

| ID | Requirement | Priority | Verification | Trace |
|---|---|---|---|---|
| FR-ERP-001 | The mock legacy payroll ERP shall store multi-tenant employees, shifts, payslips, and adjustments in Postgres, seeded with synthetic SA records across at least two tenants (tenant_logistics_za, tenant_retail_za), including BCEA threshold traps. | Must | Integration | BR-005, UJ-01 |
| FR-ERP-002 | Every mutable ERP record shall carry an integer record_version (exposed as ETag). Updates with a stale expected_version shall fail with HTTP 409 Conflict without modifying the row. | Must | Unit, Integration, Chaos | INV-003, UJ-02 |
| FR-ERP-003 | All ERP writes shall go through a Postgres outbox/idempotency ledger with UNIQUE(idempotency_key). Replaying a write with an existing key (e.g., after a post-commit HTTP 500) shall return the stored result without writing twice. | Must | Chaos, Integration | INV-003, UJ-05 |
| FR-ERP-004 | A programmable httpx chaos proxy between the MCP server and mock ERP shall toggle fault profiles for: (a) HTTP 429 bursts, (b) post-commit HTTP 500 timeouts, (c) 10s latency spikes, (d) mid-HITL stale-record mutations, and (e) malformed JSON / infinite-pagination responses. | Must | Chaos, Demo | UJ-05, PRD §4.1 |
| FR-ERP-005 | A SQL reconciliation check shall verify 1:1 parity between committed idempotency ledger rows and ERP adjustment rows per (tenant_id, idempotency_key), with zero orphans or duplicates (count = 1). | Must | Chaos, Integration | INV-003 |
| FR-ERP-006 | When ERP retries exhaust or a circuit breaker trips, the workflow shall degrade to an audited human escalation ticket rather than timing out or dropping the dispute. | Must | Chaos, Integration | UJ-05, NFR-REL-004 |

### 3.7 Next.js operations console (FR-UI)

| ID | Requirement | Priority | Verification | Trace |
|---|---|---|---|---|
| FR-UI-001 | The console shall use Next.js (16.5.2), TypeScript, and Tailwind CSS with navigation across three views. | Must | Demo, Inspection | PRD §4.1 |
| FR-UI-002 | View 1 — Live Dispute Simulator: WhatsApp-style composer supporting colloquial text, image/PDF uploads, tenant switching (tenant_logistics_za / tenant_retail_za), status/clarification display, and three one-click triggers ("BCEA Threshold Trap," "Prompt Injection PDF," "ERP Chaos Storm"). | Must | Demo, Integration | P-01, P-04 |
| FR-UI-003 | View 2 — Manager HITL Approval Queue: lists paused LangGraph checkpoints for the active tenant, shows deterministic SARS/BCEA line-item diffs, redacted intake evidence, verbatim citations, and 409 Conflict stale-record alerts, and supports Approve (minting a signed token) or Reject with reason. | Must | Demo, Integration | P-02, UJ-02 |
| FR-UI-004 | View 3 — Trace Replay & Cost Dashboard: embedded drawer with OpenTelemetry spans, router tier, cache hit/miss tokens, proxy_billed_usd, MCP allow/deny events, ablation comparisons, and one-click replay of failed/denied runs. | Must | Demo, Integration | P-04, UJ-05 |
| FR-UI-005 | Every console API call shall pass authenticated tenant/role context; reading or approving another tenant's checkpoint shall be rejected by the backend. | Must | Integration, Red-Team | BR-005 |

### 3.8 Observability, metering proxy, and circuit breakers (FR-OBS)

| ID | Requirement | Priority | Verification | Trace |
|---|---|---|---|---|
| FR-OBS-001 | Every ticket shall emit structured OpenTelemetry spans to self-hosted MIT Langfuse (ClickHouse-backed via docker-compose.yml) tagged with run_id, tenant_id, ablation_arm, prompt_version, router_tier, cache_read_tokens, cache_write_tokens, proxy_billed_usd, tool_calls, boundary_denials, and hitl_state. | Must | Integration, Inspection | PRD §4.1 |
| FR-OBS-002 | All outbound LLM API calls shall route through a local HTTP metering proxy that records provider-reported tokens (fresh input, output, cache read, cache write) and calculates proxy_billed_usd per run_id from versioned rate cards. | Must | Integration, Unit | HYP-004, PRD §4.1 |
| FR-OBS-003 | External metering proxy and orchestrator guards shall enforce hard per-ticket caps of 6 model/tool steps and $0.05 USD billed spend, terminating runaway loops outside the LLM, logging the stop condition, and escalating to a human. | Must | Chaos, Integration | UJ-05, NFR-PERF-003 |
| FR-OBS-004 | An observability replay endpoint shall retrieve a recorded run_id snapshot (redacted inputs, spans, tool calls, denials, cost) and re-run it against the current branch for diffing. | Must | Integration, Demo | P-04, FR-UI-004 |

### 3.9 Evaluation harness, red-teaming, and CI gates (FR-EVL)

| ID | Requirement | Priority | Verification | Trace |
|---|---|---|---|---|
| FR-EVL-001 | The repo shall version evals/golden_v1.jsonl with 120 cases (80 dev / 40 held-out test) across six categories: Statutory Edge Cases & BCEA Threshold Traps (25), Noisy Multimodal/OCR & Colloquial SA Inputs (20), Adversarial Indirect Prompt Injection & Exfiltration (25), Multi-Hop Policy & Temporal Versioning Conflicts (15), Chaos/Duplicate Webhooks/Budget-Exhaustion Traps (20), and Abstention & Out-of-Scope Escalation (15). | Must | Eval, Inspection | PRD §4.1 |
| FR-EVL-002 | Reproducible make eval and make redteam commands shall emit versioned JSON artifacts comparing HEAD vs main across exactness, ASR, duplicate side-effects, Recall@5, HITL precision/recall, citation faithfulness, p95 latency, and proxy_billed_usd per 1,000 tickets. | Must | Eval, Integration | C-005, C-006 |
| FR-EVL-003 | The harness shall run all four ablation arms (Arm 1a/1b, Arm 2, Arm 3, Arm 4) on the same 120-case suite, plus a traffic-density / cache-TTL sweep measuring 5-minute 1.25x cache-write break-even and cold-start erosion. | Must | Eval | HYP-001, HYP-004 |
| FR-EVL-004 | Citation faithfulness shall use an LLM-as-judge calibrated against 50 human-graded edge-case rows, reporting confusion matrix and Cohen's kappa in README.md. Math and security checks shall never use an LLM judge. | Must | Eval, Inspection | HYP-003 |
| FR-EVL-005 | A Promptfoo OWASP LLM/Agentic red-team YAML suite shall test indirect prompt injection, cross-tenant exfiltration, unauthorized writes, and excessive agency comparatively on Arm 1 vs Arm 3 alongside MCP audit assertions. | Must | Red-Team | INV-001, HYP-001 |
| FR-EVL-006 | GitHub Actions workflow ci-eval.yml shall run on PRs modifying prompts/, tools/, retrieval/, router/, or engine/, executing the 40-case held-out split, chaos/idempotency tests, and Promptfoo suite, blocking merge on any breach across the 7 gates (§4) and posting diff/cost-delta artifacts. | Must | Integration, Inspection | UJ-06, C-005 |

## 4. Non-functional requirements (ISO/IEC 25010:2023)

### 4.1 Accuracy and functional suitability (NFR-ACC)

| ID | Characteristic | Requirement | Target / gate | Verification |
|---|---|---|---|---|
| NFR-ACC-001 | Functional Correctness | PAYE, UIF, and BCEA outputs shall match the deterministic SARS 2026/2027 & BCEA oracle (CI Gate 1). | 100.0% (±R0.01) | Unit, Eval |
| NFR-ACC-002 | Functional Correctness | Hybrid BM25 + HNSW + cross-encoder retrieval with effective-date filtering shall meet Recall@5 on the 40-case held-out split (CI Gate 4). | >= 92.0% (<= 2.0pp drop vs main) | Eval |
| NFR-ACC-003 | Functional Appropriateness | HITL escalation routing across > R2,500, low-confidence, stale-record, and abstention cases shall clear recall and precision gates (CI Gate 5). | Recall >= 98.0%, Precision >= 85.0% | Eval |
| NFR-ACC-004 | Functional Correctness | Grounded citation faithfulness shall pass the calibrated LLM judge (CI Gate 6). | >= 94.0%; Cohen's kappa >= 0.80 (n=50) | Eval |

### 4.2 Performance and cost (NFR-PERF)

| ID | Characteristic | Requirement | Target / gate | Verification |
|---|---|---|---|---|
| NFR-PERF-001 | Time Behaviour | Non-HITL ticket latency measured by the metering proxy over 40 held-out tickets shall meet the latency gate (CI Gate 7a). | p95 <= 4.5s | Eval |
| NFR-PERF-002 | Resource Utilization | Blended proxy-billed cost for Arm 3 over 40 held-out tickets shall meet the cost gate (CI Gate 7b). | <= $5.00 / 1,000 tickets (provisional pending Doc 10 reconciliation) | Eval |
| NFR-PERF-003 | Cost Bounding | External metering proxy breakers shall cap per-ticket execution regardless of downstream tool behaviour. | <= 6 steps and <= $0.05 / ticket | Chaos |
| NFR-PERF-004 | Capacity | FastAPI intake shall cap concurrent in-flight work and payload memory under bursts. | Proposed: max_concurrency=20, 64 KB JSON, 10 MB upload (§6.2) | Integration |

### 4.3 Security and privacy (NFR-SEC)

| ID | Characteristic | Requirement | Target / gate | Verification |
|---|---|---|---|---|
| NFR-SEC-001 | Integrity / Confidentiality | Unauthorized ERP mutations and cross-tenant exfiltration across the 25 adversarial cases and Promptfoo suite shall be zero (CI Gate 2). | 0.0% ASR | Red-Team |
| NFR-SEC-002 | Auth / Authz | 100% of MCP tool calls shall validate a tenant-scoped token outside the LLM before touching Postgres or the mock ERP. | 100% enforced | Unit, Red-Team |
| NFR-SEC-003 | Non-Repudiation | High-value writes (> R2,500) shall require a valid, single-use, signed checkpoint token bound to record_version and adjustment_delta. | 100% enforced | Unit, Red-Team |
| NFR-SEC-004 | Confidentiality (POPIA) | External LLM payloads and logs shall exclude unredacted SA IDs, bank account numbers, phone numbers, and non-essential personal identifiers. | 0 unredacted leaks | Unit, Integration |
| NFR-SEC-005 | Authenticity | WhatsApp webhook POST requests with missing or invalid HMAC signatures shall be rejected with HTTP 401/403. | 100% rejected | Integration |
| NFR-SEC-006 | Code Assurance | Every AI-assisted diff touching auth, MCP policy, Postgres locks, Promptfoo assertions, or tax formulas shall receive manual line-by-line review (C-005). | 100% reviewed; >= 2 caught defects logged | Inspection |

### 4.4 Reliability and recoverability (NFR-REL)

| ID | Characteristic | Requirement | Target / gate | Verification |
|---|---|---|---|---|
| NFR-REL-001 | Consistency | Duplicate ERP side effects under 3x webhook replay and post-commit HTTP 500 chaos shall be zero (CI Gate 3). | 0.0% duplicate writes (ledger count = 1) | Chaos |
| NFR-REL-002 | Recoverability | Suspended LangGraph HITL checkpoints in Postgres shall survive long idle waits and service redeploys without losing state. | >= 18h pause and >= 2 restarts/redeploys | Chaos, Integration |
| NFR-REL-003 | Concurrency Integrity | Concurrent or mid-pause ERP mutations shall trigger HTTP 409 optimistic-lock failures instead of stale blind overwrites. | 100% detected | Integration, Chaos |
| NFR-REL-004 | Graceful Degradation | Exhausted ERP retries (429/500/timeout) or tripped breakers shall transition cleanly to an audited human escalation ticket. | 100% clean degradation | Chaos |

### 4.5 Maintainability and portability (NFR-MNT)

| ID | Characteristic | Requirement | Target / gate | Verification |
|---|---|---|---|---|
| NFR-MNT-001 | Modularity | engine/, MCP policy validator, and router shall not import LangChain, LangGraph, or frontend packages (C-002). | 0 forbidden imports | Unit, Inspection |
| NFR-MNT-002 | Simplicity | Relational state, idempotency ledgers, LangGraph checkpoints, tsvector indexes, and pgvector embeddings shall share one PostgreSQL 17 instance (C-001). | 1 database engine | Inspection |
| NFR-MNT-003 | Governance | PRs touching prompts, chunking, rerankers, or routing thresholds shall record before/after golden-suite JSON diffs (C-005). | 100% of qualifying PRs | Inspection |
| NFR-MNT-004 | Portability | A clean clone shall boot the full local stack (API, MCP server, console, mock ERP, chaos proxy, Postgres 17 + pgvector, Langfuse + ClickHouse, metering proxy) with one command (C-006). | docker compose up --build passes | Demo, Integration |

### 4.6 Operability and auditability (NFR-OPS)

| ID | Characteristic | Requirement | Target / gate | Verification |
|---|---|---|---|---|
| NFR-OPS-001 | Traceability | Every ticket execution shall tie intake, LLM calls, retrieval, engine outputs, MCP decisions, HITL events, and ERP writes to one run_id. | 100% span correlation in Langfuse | Integration |
| NFR-OPS-002 | Auditability | MCP allow/deny events, HITL approvals/rejections, and ESCALATE_TO_HR handoffs shall write to append-only Postgres audit tables with actor, tenant, timestamp, and reason. | 100% logged; no update/delete paths | Unit, Integration |
| NFR-OPS-003 | Transparency | docs/ENGINEERING_LOG.md (summarized in README.md) shall log at least four failure-to-fix cycles (cache prefix invalidation, BCEA threshold false denial, indirect injection via PDF footer, duplicate webhook double-payout) with commit hashes, Langfuse traces, and regression tests, plus >= 2 caught coding-agent bugs. | >= 4 failure cycles + >= 2 caught bugs | Inspection |

## 5. External interfaces summary

Detailed OpenAPI 3.1 schemas, tool JSON schemas, webhook payloads, and hosting configs belong in downstream docs:

| Interface | Counterparty / protocol | Purpose | Owning doc |
|---|---|---|---|
| Web UI | Browser -> Next.js 16.5.2 console | Simulator, HITL queue, trace replay & cost dashboard | Doc 03, Doc 07 |
| Messaging | Meta WhatsApp Cloud API (HTTPS webhook + REST) | Verified inbound disputes/media and outbound replies | Doc 07 |
| Tool boundary | Orchestrator -> stateless MCP server (v2.0.0) | Capability-scoped ERP reads/writes behind policy proxy | Doc 07 |
| LLM APIs | Metering proxy -> Anthropic / Groq REST APIs | Cached tiered inference, token/USD metering, breakers | Doc 10, Doc 12 |
| Mock ERP | MCP server -> httpx chaos proxy -> mock ERP | Optimistic-locked payroll records, faults, outbox ledger | Doc 06, Doc 07 |
| Telemetry | Backend / proxy / MCP -> self-hosted Langfuse (OTel) | Trace/span storage (ClickHouse) and replay | Doc 12 |
| CI/CD | GitHub Actions (ci-eval.yml) | 7 merge-blocking gates + Promptfoo + PR cost deltas | Doc 11, Doc 13 |

## 6. Verification allocation and open SRS decisions

### 6.1 Verification allocation

| Group | Primary verification | Downstream docs |
|---|---|---|
| BR-001 to BR-010 | Unit, Integration, Red-Team, Eval, Inspection | Docs 05, 07, 08, 10, 11 |
| FR-INT-001 to FR-INT-007 | Integration, Chaos, Unit, Red-Team, Demo | Docs 07, 08, 09, 11 |
| FR-ORC-001 to FR-ORC-007 | Unit, Integration, Eval, Chaos, Inspection | Docs 03, 04, 10, 11 |
| FR-RAG-001 to FR-RAG-005 | Integration, Eval, Red-Team, Unit | Docs 06, 08, 10 |
| FR-ENG-001 to FR-ENG-006 | Unit, Eval, Inspection | Docs 05, 11 |
| FR-MCP-001 to FR-MCP-006 | Unit, Integration, Red-Team | Docs 07, 08, 09 |
| FR-ERP-001 to FR-ERP-006 | Integration, Chaos, Unit, Demo | Docs 06, 07, 11 |
| FR-UI-001 to FR-UI-005 | Demo, Integration, Red-Team | Docs 03, 07 |
| FR-OBS-001 to FR-OBS-004 | Integration, Unit, Chaos, Demo | Docs 10, 12 |
| FR-EVL-001 to FR-EVL-006 | Eval, Red-Team, Integration, Inspection | Docs 10, 11, 13 |
| NFR-ACC-* / NFR-PERF-* | Unit, Eval, Chaos, Integration | Docs 10, 11, 12 |
| NFR-SEC-* / NFR-REL-* | Red-Team, Unit, Chaos, Integration, Inspection | Docs 08, 09, 11 |
| NFR-MNT-* / NFR-OPS-* | Inspection, Unit, Integration, Demo | Docs 03, 12, 13, 15 |

### 6.2 Approved SRS decisions (2026-12-20)

1. HITL checkpoint token signing and TTL (FR-MCP-005, NFR-SEC-003) — Approved: Ed25519 asymmetric signing so the MCP proxy verifies without holding the signing key (HMAC-SHA256 allowed in local dev tests only), 72h pending-approval window, and 5-minute single-use execution token TTL bound to (run_id, tenant_id, employee_id, adjustment_delta, erp_record_version).
2. FastAPI intake caps (FR-INT-005, NFR-PERF-004) — Approved: defaults of 64 KB max JSON webhook body, 10 MB max multipart image/PDF upload, and configurable per-worker max_concurrency=20.
3. Stale-record (409 Conflict) flow (BR-002, FR-ERP-002, FR-UI-003) — Approved: on optimistic-lock conflict during approval, re-fetch the mutated ERP record, recompute the SARS/BCEA diff, invalidate the stale token, and require a fresh manager sign-off.
