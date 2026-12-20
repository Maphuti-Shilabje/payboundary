# ADR-008: Postgres Outbox Idempotency Ledger and Optimistic Locking

Status: Accepted (2026-12-20)

## Context
Messaging platforms retry webhooks on timeouts, and flaky legacy ERPs can commit a write and return HTTP 500 before the caller sees the response. Meanwhile, an employee's ERP payroll record can mutate during an 18-hour manager approval pause.

## Decision
Combine three Postgres-backed guarantees:
1. Webhook dedup table with `UNIQUE(tenant_id, message_id)` at intake.
2. Outbox/idempotency ledger with `UNIQUE(tenant_id, idempotency_key)` storing status and committed response payload so retries return the original result without writing twice.
3. Integer `record_version` column (exposed as HTTP `ETag`) on mutable ERP records; conditional updates require `If-Match` and return `409 Conflict` on mismatch, forcing re-fetch, diff recomputation, and fresh manager approval.

## Alternatives considered
- In-memory dedup sets or Redis TTL keys: lost on restart and not atomic with Postgres ERP commits.
- Blind last-write-wins updates: silently overwrites concurrent payroll changes after long HITL waits.

## Consequences
- Good: provably 0% duplicate writes under replay and post-commit 500s; safe concurrent approvals.
- Trade-off: slightly more SQL plumbing and an explicit 409 refresh path in the Next.js manager queue.
