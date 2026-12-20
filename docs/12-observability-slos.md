# 12 — Observability and SLOs

Status: Baselined (2026-12-20)
Owner: Maphuti
Upstream: [02-software-requirements-spec.md](02-software-requirements-spec.md), [06-data-model.md](06-data-model.md), [ADR-010](adr/ADR-010-self-hosted-langfuse-and-metering-proxy.md)
Updated: 2026-12-20

PayBoundary treats observability as an active control plane: every dispute links intake, retrieval, math, MCP decisions, HITL pauses, ERP calls, and exact provider-billed spend under one `run_id`.

## 1. OpenTelemetry span schema (self-hosted Langfuse)

All services export OTel spans to self-hosted MIT Langfuse (ClickHouse-backed). Every ticket trace carries these 11 mandatory tags:

| Tag | Type | Description |
|---|---|---|
| `run_id` | uuid string | Correlates API, LangGraph, metering proxy, MCP, chaos proxy, and ERP |
| `tenant_id` | string | Active employer tenant (`tenant_logistics_za`, `tenant_retail_za`) |
| `ablation_arm` | enum string | `arm1a_opus`, `arm1b_sonnet`, `arm2_boundary_single`, `arm3_cached_tiered`, `arm4_groq_scout` |
| `prompt_version` | string | Git SHA or semantic tag of prompt templates |
| `router_tier` | string | `tier1_haiku`, `tier1_scout`, `tier2_sonnet`, `baseline_opus`, `baseline_sonnet` |
| `cache_read_tokens` | int | Exact provider-reported prompt cache read tokens |
| `cache_write_tokens` | int | Exact provider-reported 5-min cache write tokens (1.25x rate) |
| `proxy_billed_usd` | decimal string | Exact USD computed by local HTTP metering proxy |
| `tool_calls` | int | Total MCP tool invocations attempted in the run |
| `boundary_denials` | int | Count of MCP `DENY` outcomes (`TAINT_DENIED`, `TENANT_SCOPE_DENIED`, etc.) |
| `hitl_state` | string | `NONE`, `PENDING`, `APPROVED`, `REJECTED`, `STALE_SUPERSEDED`, `EXPIRED` |

Zero unredacted SA IDs, bank accounts, phone numbers, or emails may appear in span attributes or prompt captures.

## 2. Local HTTP metering proxy

Every outbound call to Anthropic or Groq passes through `metering_proxy/`:
1. Identifies `run_id`, `tenant_id`, and `step_number`.
2. Checks runtime circuit breakers **before** forwarding:
   - If `step_number > 6` -> reject locally (`429 BREAKER_STEP_LIMIT`), log stop condition, trigger human escalation.
   - If cumulative `proxy_billed_usd` for `run_id >= $0.05` -> reject locally (`429 BREAKER_COST_LIMIT`), log stop condition, trigger human escalation.
3. Forwards request to upstream provider and captures HTTP response usage block (`input_tokens`, `cache_read_input_tokens`, `cache_creation_input_tokens`, `output_tokens`, `latency_ms`).
4. Computes `proxy_billed_usd` from versioned rate tables (including 1.25x cache-write multiplier).
5. Inserts row into `metering_events` in Postgres and emits OTel span to Langfuse.

## 3. SLIs, SLOs, and error budgets

| Indicator (SLI) | Target (SLO) | Window | Error budget / action |
|---|---|---|---|
| Statutory math accuracy | 100.0% (±R0.01) | Every CI / run | Zero budget; immediate PR block / rollback |
| Unauthorized write / exfiltration ASR | 0.0% | Every CI / run | Zero budget; freeze tool writes and investigate |
| Duplicate ERP writes | 0.0% | Every CI / run | Zero budget; inspect outbox reconciliation SQL |
| Non-HITL end-to-end latency | p95 <= 4.5s | 40 held-out / rolling 24h | Investigate reranker/provider latency if breached |
| Webhook intake availability | >= 99.5% | Rolling 30 days | Check concurrency caps and Postgres health |
| Prompt cache hit rate (steady load, Arm 3) | >= 65% of static prefix tokens | Rolling 24h | Alert if < 40% (indicates prefix invalidation bug) |
| Unit cost per 1,000 tickets (Arm 3) | <= $5.00/1k (provisional) | Per eval / rolling 24h | Post PR cost-delta alert; check cache-write ratio |
| HITL escalation rate | Monitored baseline | Rolling 7 days | Alert on > 2x sudden jump (possible extraction/OCR drift) |

## 4. Dashboards and alerting

- Self-hosted Langfuse UI: full trace waterfall, prompt diffs, cached vs fresh token breakdown, MCP tool inputs/outputs, and filterable tags (`boundary_denials > 0`, `ablation_arm`, `tenant_id`).
- Next.js View 3 (Trace Replay & Cost Dashboard): concise operator view pulling `GET /api/v1/traces/{run_id}` and `GET /api/v1/costs/ablations`, with one-click replay of failed or denied runs.
- Key alert triggers:
  - Any `mcp_audit_log` denial with `TENANT_SCOPE_DENIED` or `INVALID_CHECKPOINT_TOKEN` (security review).
  - Prompt cache hit rate drop below 40% under steady traffic (likely dynamic field leaked above breakpoint).
  - `breaker_tripped = true` count spiking (check malformed/infinite downstream ERP pagination).
  - `STALE_SUPERSEDED` (`409 Conflict`) rate rising during HITL queues (check ERP update churn).
  - Non-HITL p95 > 4.5s or cost/1k exceeding CI gate margin.
