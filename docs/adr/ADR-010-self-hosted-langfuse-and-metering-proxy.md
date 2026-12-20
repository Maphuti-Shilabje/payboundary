# ADR-010: Self-Hosted MIT Langfuse and Independent HTTP Metering Proxy

Status: Accepted (2026-12-20)

## Context
Cloud observability free tiers cap monthly units aggressively (e.g., Langfuse Cloud Hobby 50,000 units/mo, where every LLM call and tool span counts separately). Relying on the LLM framework's own token estimates also misses tokenizer shifts (Claude 4.7+/5.5 ~30% split increase), hidden tool-schema overhead (286+ tokens/request), and cache-write multipliers.

## Decision
Self-host MIT-licensed Langfuse backed by ClickHouse via `docker-compose.yml` for OpenTelemetry span capture and replay, and place a small independent local HTTP metering proxy in front of Anthropic/Groq APIs. The proxy reads actual provider-reported token usage (fresh input, output, cache read, cache write), computes `proxy_billed_usd` from versioned rate cards, writes `metering_events` to Postgres, and enforces hard 6-step and $0.05/ticket circuit breakers outside the LLM.

## Alternatives considered
- Langfuse Cloud Hobby: quickly exhausts monthly span caps during 120-case multi-arm evals and chaos runs.
- Framework-side token counting callbacks: drift from provider invoices and cannot enforce an external hard dollar breaker if the agent loop hangs.
- Prometheus + Grafana only: strong for infra metrics, weak for inspecting individual multi-step prompts, tool payloads, and trace replay.

## Consequences
- Good: unlimited local tracing, exact invoice-aligned cost tracking across ablation arms, enforceable external step/dollar kill switches.
- Trade-off: ClickHouse adds local RAM footprint in Docker Compose.
