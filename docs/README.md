# PayBoundary — Documentation

Status: Baselined (2026-12-20). Implementation in progress.

PayBoundary is an eval-gated payroll and statutory exception agent for South African employers. Employees raise payroll disputes over WhatsApp. The AI layer handles reading, triage, and policy lookup; plain Python handles SARS/BCEA math; a stateless MCP proxy handles authorization and taint checks; managers approve high-risk changes in a web console; CI gates every change with evals, red-teaming, and cost budgets.

## Standards we follow

- Architecture description: arc42 (v8)
- Diagrams: C4 model (Mermaid sources in docs/diagrams/, rendered as PNG)
- Requirements: ISO/IEC/IEEE 29148:2018 conventions
- Quality attributes: ISO/IEC 25010:2023
- Decisions: MADR 4.x
- Security: STRIDE, OWASP Top 10 for LLM Apps (2025), OWASP Agentic AI threats
- Privacy: POPIA (Act 4 of 2013)
- Interfaces: OpenAPI 3.1, JSON Schema 2020-12, MCP
- Testing: ISO/IEC/IEEE 29119-3 conventions
- Operations: SLOs, error budgets, runbooks

## Document index

| # | Document | Status | Owner |
|---|---|---|---|
| 00 | [Project Brief](00-project-brief.md) | Baselined | Maphuti |
| 01 | [Product Requirements (PRD)](01-product-requirements.md) | Baselined | Maphuti |
| 02 | [Software Requirements Specification (SRS)](02-software-requirements-spec.md) | Baselined | Maphuti |
| 03 | [Architecture Description (arc42)](03-architecture-arc42.md) | Baselined | Maphuti |
| 04 | [Architecture Decision Records (12 ADRs)](adr/README.md) | Baselined | Maphuti |
| 05 | [Statutory Domain Specification (SARS / BCEA)](05-domain-statutory-spec.md) | Baselined | Maphuti |
| 06 | [Data Model](06-data-model.md) | Baselined | Maphuti |
| 07 | [API & MCP Tool Contracts](07-api-and-tool-contracts.md) | Baselined | Maphuti |
| 08 | [Security Threat Model](08-security-threat-model.md) | Baselined | Maphuti |
| 09 | [POPIA Privacy Assessment](09-privacy-popia-assessment.md) | Baselined | Maphuti |
| 10 | [Evaluation Plan](10-evaluation-plan.md) | Baselined | Maphuti |
| 11 | [Test Strategy](11-test-strategy.md) | Baselined | Maphuti |
| 12 | [Observability & SLOs](12-observability-slos.md) | Baselined | Maphuti |
| 13 | [Deployment & Operations](13-deployment-operations.md) | Baselined | Maphuti |
| 14 | [Risk Register](14-risk-register.md) | Baselined | Maphuti |
| 15 | [Delivery Roadmap](15-delivery-roadmap.md) | Baselined | Maphuti |
| 16 | [Traceability Matrix](16-traceability-matrix.md) | Baselined | Maphuti |
| 17 | [Glossary](17-glossary.md) | Baselined | Maphuti |

Lifecycle: Not started -> Draft -> In review -> Approved -> Baselined -> Superseded.

## Reading order

1. Project brief: selected scope and engineering guardrails.
2. PRD: problem, users, journeys, and what we are measuring.
3. SRS: testable requirements.
4. Statutory domain spec: the SARS and BCEA rules the engine implements.
5. arc42 and ADRs: structure and design decisions.
6. Data, API, security, and privacy docs: detailed design.
7. Eval, test, and observability docs: how we verify and monitor it.
8. Deployment, risk, roadmap, and traceability docs: how it ships.

## Conventions

- ID prefixes: `FR-<area>-NNN` (functional), `NFR-<attribute>-NNN` (non-functional), `BR-NNN` (business rule), `C-NNN` (constraint).
- Modeled vs measured: projected numbers are labeled modeled. Only numbers recorded by the metering proxy or eval harness are labeled measured.
- Branching and commits: see [CONTRIBUTING.md](../CONTRIBUTING.md) for the commit convention, PR/eval rules, and recommended commit sequence.
