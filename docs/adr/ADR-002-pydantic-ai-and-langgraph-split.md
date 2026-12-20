# ADR-002: Split Extraction (Pydantic AI) from Durable Orchestration (LangGraph)

Status: Accepted (2026-12-20)

## Context
Overloading a single agent framework with extraction schemas, tax logic, routing, and persistence makes workflows brittle and hides bugs inside opaque callbacks. At the same time, high-value payroll approvals pause for 18+ hours across backend redeploys, which requires durable checkpointing.

## Decision
Use Pydantic AI 2.x (2.57.0) strictly for typed structured extraction and model-agnostic provider calls, and LangGraph 1.2.x (1.2.16) strictly for state transitions and Postgres-backed `interrupt()` checkpointing via `AsyncPostgresSaver`. Keep tax math, routing, and MCP policy enforcement outside both frameworks in plain Python.

## Alternatives considered
- Raw SDK loops + custom Postgres state machine: minimal abstractions, but re-invents durable interrupt/resume serialization that LangGraph already tests heavily.
- LangChain high-level agents for everything: too opaque, weaker type guarantees on noisy OCR extraction, harder to audit security boundaries.
- CrewAI / AutoGen multi-agent swarm: adds token overhead and unpredictable loops without helping regulated single-ticket payroll adjudication.

## Consequences
- Good: typed extraction contracts, durable multi-hour HITL pauses surviving container restarts, clean isolation of business logic.
- Trade-off: two AI libraries in backend dependencies; requires enforcing import boundaries via tests (C-002).
