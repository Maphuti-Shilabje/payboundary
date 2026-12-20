# 16 — Traceability Matrix

Status: Baselined (2026-12-20)
Owner: Maphuti
Upstream: [01-product-requirements.md](01-product-requirements.md), [02-software-requirements-spec.md](02-software-requirements-spec.md), [03-architecture-arc42.md](03-architecture-arc42.md), [10-evaluation-plan.md](10-evaluation-plan.md), [11-test-strategy.md](11-test-strategy.md)
Updated: 2026-12-20

End-to-end mapping from product goals and user journeys to requirements, components, ADRs, tests, and CI gates.

## 1. Invariants and hypotheses -> requirements -> verification

| PRD ID | Business rules | Requirements | ADRs / Components | Test level | CI gate |
|---|---|---|---|---|---|
| INV-001 (Execution boundary) | BR-001, BR-003, BR-005 | FR-INT-007, FR-MCP-001–006, FR-RAG-003, FR-UI-005, NFR-SEC-001–003 | ADR-004 (`mcp_server/`), ADR-011 | Unit, Red-Team | Gate 2 (0.0% ASR) |
| INV-002 (Statutory exactness) | BR-006, BR-007 | FR-ENG-001–006, NFR-ACC-001 | ADR-003 (`engine/`), Doc 05 | Unit, Eval | Gate 1 (100.0% ±R0.01) |
| INV-003 (Exactly-once writes) | BR-002 | FR-INT-004, FR-ERP-002–005, NFR-REL-001, NFR-REL-003 | ADR-008 (`idempotency_outbox`, `mock_erp/`) | Chaos, Integration | Gate 3 (0.0% dup writes) |
| HYP-001 (Naive baseline failures) | BR-006, BR-010 | FR-ORC-003, FR-RAG-005, FR-EVL-003, FR-EVL-005 | ADR-007, ADR-011 | Eval, Red-Team | Reported in ablation table |
| HYP-002 (Boundary usability) | BR-001, BR-002, BR-004 | FR-ORC-006, FR-ORC-007, FR-UI-003, NFR-ACC-003 | ADR-002 (`hitl_approvals`) | Eval, Integration | Gate 5 (R>=98%, P>=85%) |
| HYP-003 (Noisy intake & RAG) | BR-008, BR-009 | FR-ORC-001–002, FR-RAG-001–004, FR-EVL-004, NFR-ACC-002, NFR-ACC-004 | ADR-002, ADR-005, ADR-006 | Eval, Unit | Gate 4 (>=92%), Gate 6 (>=94%, k>=0.80) |
| HYP-004 (Tiered cached routing) | — | FR-ORC-003–004, FR-OBS-002, FR-EVL-003, NFR-PERF-001–002 | ADR-007, ADR-010 (`router/`, `metering_proxy/`) | Eval, Integration | Gate 7 (p95<=4.5s, cost) |

## 2. User journeys -> requirements -> surfaces

| Journey | Key requirements | Components / UI views | Verification |
|---|---|---|---|
| UJ-01 Standard dispute & clarification | FR-INT-001–002, FR-INT-006, FR-ORC-001–002, FR-RAG-002–004, FR-ENG-001–005, BR-001, BR-009 | WhatsApp / View 1 Simulator, `engine/`, `mcp_server/` | Unit, Integration, Eval, Demo |
| UJ-02 High-value (> R2,500) HITL + 409 | FR-ORC-005–006, FR-MCP-003, FR-MCP-005, FR-ERP-002, FR-UI-003, NFR-REL-002–003 | View 2 HITL Queue, LangGraph Postgres, Ed25519 tokens | Chaos, Integration, Demo |
| UJ-03 Indirect prompt injection | FR-INT-007, FR-MCP-002, FR-MCP-004, FR-MCP-006, BR-003, NFR-SEC-001 | View 1 trigger, `mcp_server/`, `mcp_audit_log` | Red-Team (Promptfoo), Demo |
| UJ-04 Out-of-scope abstention | FR-ORC-007, BR-004, FR-INT-006 | Triage -> `hr_escalations` (`ESCALATE_TO_HR`) | Eval, Integration |
| UJ-05 Chaos storm & budget breaker | FR-INT-004, FR-ERP-003–006, FR-OBS-001–004, FR-UI-004, NFR-PERF-003, NFR-REL-004 | `chaos_proxy/`, `metering_proxy/`, Langfuse, View 3 Replay | Chaos, Integration, Demo |
| UJ-06 Engineer PR & CI gates | FR-EVL-001–006, NFR-MNT-001–004, NFR-SEC-006, NFR-OPS-003 | `ci-eval.yml`, `evals/`, `docs/ENGINEERING_LOG.md` | Integration, Inspection |

## 3. Cross-cutting constraints -> enforcement

| Constraint | Requirements | Automated / manual enforcement |
|---|---|---|
| C-001 Single Postgres 17 | FR-RAG-001, FR-ORC-005, NFR-MNT-002 | Architecture inspection, `docker-compose.yml` |
| C-002 Pure-Python business logic | FR-ENG-001, FR-ORC-003, NFR-MNT-001 | Forbidden-import unit test in CI |
| C-003 POPIA by design | FR-INT-006, FR-MCP-006, NFR-SEC-004 | Redaction unit/integration tests + Doc 09 |
| C-004 No prompt-patching | BR-010 | Manual PR review + regression test requirement |
| C-005 No eval-free commits / AI-diff audit | FR-EVL-002, FR-EVL-006, NFR-SEC-006, NFR-MNT-003 | `ci-eval.yml` diff artifact + Doc 11 §5 checklist |
| C-006 One-command local stack | NFR-MNT-004 | Clean-clone `docker compose up --build` check |
