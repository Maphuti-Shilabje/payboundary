# ADR-004: Stateless MCP Server Wrapped in an External Capability Policy Proxy

Status: Accepted (2026-12-20)

## Context
System-prompt guardrails do not stop indirect prompt injection when untrusted PDFs/messages share context with ERP write tools. Wrapping tools in an authenticated, policy-enforced boundary outside the model is necessary to satisfy INV-001.

## Decision
Expose ERP read/write tools through a stateless MCP server using the Python MCP SDK v2.0.0 (`2026-07-28` stateless spec), fronted by a framework-free capability policy proxy that enforces: tenant-scoped auth tokens, R2,500 mandatory HITL cap, taint denial for `untrusted_external` write triggers, PII redaction on outputs, Ed25519 checkpoint token verification, and append-only Postgres audit logging.

## Alternatives considered
- System-prompt rules ("never approve > R2,500"): bypassed by indirect prompt injection.
- Input classifier only (e.g., Prompt Guard): reduces ASR but still has non-zero bypass and false-positive rates; cannot enforce tenant isolation or token signatures.
- Direct REST calls inside LangGraph nodes: loses standardized tool contracts and makes policy bypass easier during refactors.

## Consequences
- Good: hard, auditable fail-closed boundary outside the LLM; reusable MCP contract tested directly by Promptfoo.
- Trade-off: extra hop and explicit provenance metadata plumbing through orchestrator state.
