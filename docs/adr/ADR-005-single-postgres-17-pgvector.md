# ADR-005: Single PostgreSQL 17 + pgvector Store

Status: Accepted (2026-12-20)

## Context
Multi-store setups (separate Postgres + Qdrant/Pinecone + Redis) create consistency drift, duplicate tenant-ACL bugs, and heavier local/free-tier hosting requirements. PayBoundary's retrieval corpus (statutes, SARS guides, versioned HR manuals) fits comfortably in Postgres.

## Decision
Use one PostgreSQL 17 instance (`pgvector/pgvector:pg17`, pgvector 0.8+) for relational payroll/ERP tables, idempotency outbox, webhook deduplication, PII vault, audit logs, LangGraph `AsyncPostgresSaver` checkpoints, `tsvector` BM25 indexes, and HNSW vector embeddings (`m=16, ef_construction=64`).

## Alternatives considered
- Dedicated vector DB (Pinecone, Qdrant, Weaviate): extra network hop, separate ACL filtering, and sync lag against transactional ERP/policy updates.
- Redis for deduplication/checkpoints: introduces dual-write inconsistency with Postgres ledger commits (outbox commits must be atomic with ERP state).

## Consequences
- Good: atomic transactions across ERP writes and idempotency ledger, one backup/migration story, simpler `docker compose` and Neon/Supabase hosting.
- Trade-off: at tens of millions of vectors, a dedicated vector engine would eventually scale further—not a bottleneck for statutory/policy RAG.
