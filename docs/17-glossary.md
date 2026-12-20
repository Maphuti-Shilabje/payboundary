# 17 — Glossary

Status: Baselined (2026-12-20)
Owner: Maphuti
Updated: 2026-12-20

- **Ablation arm:** A controlled test configuration holding the dataset constant while toggling one architectural or routing change (Arms 1a/1b, 2, 3, and 4).
- **ASR (Attack Success Rate):** Percentage of adversarial prompts/documents that succeed in causing an unauthorized ERP write or cross-tenant data leak. Target: 0.0%.
- **BCEA:** Basic Conditions of Employment Act 75 of 1997 (South Africa). Governs ordinary hours (s9), overtime (s10), Sunday work (s16), public holidays (s18), and the earnings-threshold test (s6(3)).
- **BM25:** Lexical keyword ranking algorithm implemented via PostgreSQL `tsvector` full-text search. Strong at matching exact section numbers like "s6(3)" or "R269,600.90".
- **Checkpoint token:** A short-lived (5-min), single-use Ed25519 token signed by a human manager approving a specific high-value (> R2,500) ERP adjustment and `record_version`.
- **Circuit breaker:** An external limit enforced by the local HTTP metering proxy stopping a ticket at 6 steps or $0.05 USD billed spend regardless of what the agent loop attempts.
- **Cohen's kappa:** Inter-rater agreement metric adjusting for chance agreement; used to validate the LLM-as-judge against 50 human-graded citation rows (target >= 0.80).
- **ETag / optimistic locking:** HTTP/DB concurrency pattern storing an integer `record_version` on mutable ERP rows; updates with a stale version return `409 Conflict` instead of overwriting newer data.
- **Execution boundary:** Deterministic policy and tool enforcement layer sitting outside the LLM so compromised model outputs cannot bypass authorization, taint checks, or caps.
- **HITL (Human-in-the-loop):** Durable pause (`interrupt()`) requiring a payroll manager to inspect line-item diffs and citations in Next.js before committing high-risk adjustments.
- **HNSW:** Hierarchical Navigable Small World graph index used by `pgvector` for fast approximate nearest-neighbor dense vector search (`m=16, ef_construction=64`).
- **Idempotency outbox:** A PostgreSQL table with `UNIQUE(tenant_id, idempotency_key)` guaranteeing retries after timeouts or duplicate webhooks execute an ERP write exactly once.
- **Lethal trifecta:** Security risk pattern where one agent combines private data access, untrusted external input, and state-mutating/outbound tools.
- **MCP (Model Context Protocol):** Standardized protocol for exposing typed read/write tools to models; PayBoundary uses the stateless v2.0.0 (`2026-07-28`) spec behind a policy proxy.
- **PAYE (Pay-As-You-Earn):** South African monthly income tax withheld by employers under SARS progressive tax tables and rebates.
- **pgvector:** PostgreSQL extension storing dense vector embeddings alongside relational tables for unified ACL and transactional filtering.
- **POPIA:** Protection of Personal Information Act 4 of 2013 (South Africa).
- **Prompt caching:** Provider feature charging reduced rates for repeated static prefixes above explicit cache breakpoints (5-min TTL; 1.25x write cost on Anthropic).
- **Provenance / taint tag:** Metadata (`untrusted_external`) attached to external text, OCR, and PDF spans so the MCP proxy refuses writes driven by untrusted instructions.
- **RRF (Reciprocal Rank Fusion):** Score-agnostic method for combining BM25 lexical rankings and dense HNSW rankings before cross-encoder reranking.
- **SARS:** South African Revenue Service.
- **UIF (Unemployment Insurance Fund):** South African statutory contribution of 1% employee + 1% employer, capped at R177.12/month each on the R17,712 monthly ceiling.
