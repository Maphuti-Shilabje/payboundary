# ADR-009: Programmable httpx Chaos Proxy Between MCP and Mock ERP

Status: Accepted (2026-12-20)

## Context
Clean unit tests against a happy-path mock ERP hide retry storms, duplicate payouts, hung timeouts, stale-record collisions, and infinite-pagination loops that break real agent deployments.

## Decision
Place a lightweight, runtime-configurable `httpx` chaos proxy between the stateless MCP server and the mock legacy payroll ERP. Support toggleable fault profiles (via API header or scenario trigger): HTTP 429 bursts, post-commit HTTP 500 timeouts (write succeeds, client gets 500), 10s latency spikes, mid-HITL record version bumps, and malformed JSON / infinite pagination responses.

## Alternatives considered
- Toxiproxy or Istio fault injection: great for network-level drops, harder to simulate application-level "post-commit 500" or mid-pause ERP mutation cleanly inside pytest and CI.
- Hardcoding random failures inside mock ERP: couples test fault scenarios to business data storage.

## Consequences
- Good: reproducible chaos scenarios usable in pytest, CI Gate 3, and the Next.js "ERP Chaos Storm" button without changing ERP code.
- Trade-off: one extra local service container in Docker Compose.
