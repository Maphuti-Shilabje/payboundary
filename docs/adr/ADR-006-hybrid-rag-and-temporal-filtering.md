# ADR-006: Hybrid BM25 + HNSW + Cross-Encoder Reranking with Temporal ACL Filtering

Status: Accepted (2026-12-20)

## Context
Dense-only vector search misses exact South African statutory citations ("BCEA s6(3)", "R269,600.90", "EMP201") and cannot safely separate superseded 2025 HR rules from active 2026/2027 guidance or isolate tenant-specific policies.

## Decision
Implement hybrid retrieval in Postgres combining `tsvector` BM25 lexical search and `pgvector` HNSW dense similarity, fused via reciprocal rank fusion (RRF) and re-ranked by a cross-encoder reranker to return top-5 chunks. Apply mandatory SQL-level `tenant_id` ACL and `effective_from`/`effective_to` date filters before ranking. Keep a `dense_only` switch for Arm 1 ablation.

## Alternatives considered
- Dense-only embeddings: weak on exact statutory section IDs, numbers, and acronyms.
- Post-filtering ACLs/dates in Python after top-k search: risks leaking unauthorized chunks or dropping relevant active chunks out of top-k.
- Putting the entire BCEA/SARS corpus in the prompt: blows up token budget on every turn and still risks mixing superseded clauses.

## Consequences
- Good: high citation Recall@5 (>= 92%), deterministic tenant and date isolation, verifiable verbatim excerpts.
- Trade-off: cross-encoder reranking adds modest CPU/API latency that must fit inside the 4.5s non-HITL p95 budget.
