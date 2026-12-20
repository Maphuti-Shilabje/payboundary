# PayBoundary

Payroll and statutory exception agent for South African employers (SARS 2026/2027 PAYE/UIF and BCEA s6(3)/s10/s16/s18).

The LLM only handles noisy intake, triage, and policy lookup. Tax and overtime math run in plain Python (`engine/`), authorization and taint checks sit outside the model in a stateless MCP policy proxy, high-value adjustments pause for manager sign-off in Next.js, and every AI change is gated by evals and Promptfoo in CI.

## Quick start

```bash
cp .env.example .env
uv sync
make test
make eval
make up
```

## Layout

- `engine/` — pure-Python `Decimal` SARS 2026/2027 & BCEA calculation engine
- `metering_proxy/` — local HTTP LLM proxy logging exact tokens/USD with 6-step and $0.05/ticket breakers
- `migrations/` — PostgreSQL 17 + `pgvector` schema, two-tenant seed, and outbox reconciliation SQL
- `evals/` — `golden_v1.jsonl` benchmark and eval runner
- `router/`, `backend/`, `mcp_server/`, `chaos_proxy/`, `mock_erp/`, `web/` — Phases 2–4 services
- `docs/` — baselined specs, ADRs, and rendered diagrams ([index](docs/README.md))
- `docs/ENGINEERING_LOG.md` — empirical failure-to-fix log and caught coding-agent bugs

## Docs

- [Documentation index](docs/README.md)
- [Commit strategy](CONTRIBUTING.md)
- [Delivery roadmap](docs/15-delivery-roadmap.md)
