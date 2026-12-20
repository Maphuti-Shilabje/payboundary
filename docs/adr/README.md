# Architecture Decision Records (ADRs)

PayBoundary uses concise MADR 4.x records to document major technical choices and trade-offs.

| ADR | Decision | Status |
|---|---|---|
| [ADR-001](ADR-001-fastapi-nextjs-stack.md) | FastAPI (Python 3.12+) backend and Next.js (TypeScript) console | Accepted |
| [ADR-002](ADR-002-pydantic-ai-and-langgraph-split.md) | Split extraction (Pydantic AI v2) from durable orchestration (LangGraph) | Accepted |
| [ADR-003](ADR-003-pure-python-statutory-engine.md) | Pure, framework-free Python Decimal statutory engine | Accepted |
| [ADR-004](ADR-004-stateless-mcp-capability-proxy.md) | Stateless MCP server wrapped in an external capability policy proxy | Accepted |
| [ADR-005](ADR-005-single-postgres-17-pgvector.md) | Single PostgreSQL 17 + pgvector 0.8+ store | Accepted |
| [ADR-006](ADR-006-hybrid-rag-and-temporal-filtering.md) | Hybrid BM25 + HNSW + cross-encoder rerank with ACL and effective dates | Accepted |
| [ADR-007](ADR-007-cached-tiered-routing-and-ablation.md) | Pure-Python 80/20 cached tiered router with 4 ablation arms | Accepted |
| [ADR-008](ADR-008-postgres-outbox-idempotency-and-optimistic-locking.md) | Postgres UNIQUE outbox ledger and optimistic locking (ETag / 409) | Accepted |
| [ADR-009](ADR-009-programmable-httpx-chaos-proxy.md) | Programmable httpx chaos proxy between MCP and mock ERP | Accepted |
| [ADR-010](ADR-010-self-hosted-langfuse-and-metering-proxy.md) | Self-hosted MIT Langfuse plus independent HTTP metering proxy | Accepted |
| [ADR-011](ADR-011-promptfoo-owasp-and-ci-eval-gates.md) | Promptfoo OWASP red-teaming and 7 blocking GitHub Actions CI gates | Accepted |
| [ADR-012](ADR-012-whatsapp-cloud-api-and-web-simulator.md) | Live Meta WhatsApp Cloud API paired with a Next.js web simulator | Accepted |
