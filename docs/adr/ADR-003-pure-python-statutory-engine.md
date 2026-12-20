# ADR-003: Pure-Python Decimal Statutory Engine

Status: Accepted (2026-12-20)

## Context
Unassisted LLMs make arithmetic and statutory rule errors—most visibly on BCEA s6(3) threshold traps where overtime pushes gross pay above R22,466.74/month even though base pay sits below it. Financial calculations cannot tolerate floating-point drift or prompt-based patching.

## Decision
Implement all SARS 2026/2027 PAYE/UIF and BCEA s6(3)/s10/s16/s18 rules in `engine/` as pure, framework-free Python using `decimal.Decimal` with `ROUND_HALF_UP` cent rounding and versioned effective-dated parameter tables. Forbid LLM, network, and LangGraph imports inside `engine/`.

## Alternatives considered
- Letting the LLM calculate tax/OT with tool-verified hints: still allows silent drift and rounding errors.
- SQL stored procedures for payroll math: harder to unit-test independently and version-control alongside golden evals.
- Third-party payroll SaaS API: external dependency, cost, and black-box logic that cannot run deterministically in CI.

## Consequences
- Good: 100% deterministic, fast unit tests, exact ±R0.01 reproducibility, easy tax-year rollover via parameter tables.
- Trade-off: we maintain the statutory tables and worked-case tests ourselves as legislation changes.
