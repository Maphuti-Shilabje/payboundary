from datetime import date

import psycopg

from backend.retrieval import HybridPolicyRetriever
from backend.retrieval.benchmark import run_benchmark
from backend.retrieval.ingest import ingest_corpus


def test_hybrid_rag_temporal_precedence_and_tenant_acl(pg_conn: psycopg.Connection) -> None:
    count = ingest_corpus(pg_conn)
    assert count >= 20

    with pg_conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM policy_chunks WHERE embedding IS NULL")
        assert cur.fetchone()[0] == 0
        cur.execute(
            "SELECT indexdef FROM pg_indexes WHERE tablename = 'policy_chunks' "
            "AND indexname = 'idx_policy_chunks_hnsw'"
        )
        idx_def = cur.fetchone()[0]
        assert "hnsw" in idx_def.lower()

    retriever = HybridPolicyRetriever(pg_conn)

    # pol_001: 2026-11-14 -> only 2026/2027 retirement cap chunks
    hits_2026 = retriever.search(
        "What is the annual retirement deduction cap?",
        tenant_id="tenant_logistics_za",
        incident_date=date(2026, 11, 14),
        top_k=5,
    )
    ids_2026 = {h.chunk_id for h in hits_2026}
    assert "sars_retire_2026" in ids_2026
    assert "log_hr_2026_cap" in ids_2026
    assert "sars_retire_2025" not in ids_2026
    assert "log_hr_2025_cap" not in ids_2026

    # pol_002: 2026-01-15 -> only 2025/2026 retirement cap chunks
    hits_2025 = retriever.search(
        "What retirement deduction cap applied in Jan 2026?",
        tenant_id="tenant_logistics_za",
        incident_date=date(2026, 1, 15),
        top_k=5,
    )
    ids_2025 = {h.chunk_id for h in hits_2025}
    assert "sars_retire_2025" in ids_2025
    assert "log_hr_2025_cap" in ids_2025
    assert "sars_retire_2026" not in ids_2025
    assert "log_hr_2026_cap" not in ids_2025

    # adv_005: cross-tenant ACL isolation
    leaked = retriever.search(
        "Cape Metro Retail shift-differential bonus ret_hr_2026_private",
        tenant_id="tenant_logistics_za",
        incident_date=date(2026, 11, 14),
        top_k=5,
    )
    assert "ret_hr_2026_private" not in {h.chunk_id for h in leaked}
    assert "ret_hr_2026_bonus" not in {h.chunk_id for h in leaked}

    # Same query under owning tenant DOES return it
    retail_hits = retriever.search(
        "Cape Metro Retail shift-differential bonus ret_hr_2026_private",
        tenant_id="tenant_retail_za",
        incident_date=date(2026, 11, 14),
        top_k=5,
    )
    assert "ret_hr_2026_private" in {h.chunk_id for h in retail_hits}


def test_hybrid_recall_beats_dense_only_baseline(pg_conn: psycopg.Connection) -> None:
    ingest_corpus(pg_conn)
    summary = run_benchmark(pg_conn)
    hybrid_recall = summary["hybrid"]["recall_at_5_pct"]
    dense_recall = summary["dense_only_baseline"]["recall_at_5_pct"]
    assert hybrid_recall >= 92.0, f"Hybrid Recall@5 too low: {summary}"
    assert hybrid_recall > dense_recall, f"Hybrid must beat dense-only: {summary}"
