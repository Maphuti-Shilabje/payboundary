import math
from datetime import date

from backend.retrieval import (
    CandidateChunk,
    CrossEncoderReranker,
    LocalSemanticEmbedder,
    reciprocal_rank_fusion,
)
from backend.retrieval.retriever import build_acl_date_where_clause


def test_local_embedder_produces_unit_1536_vector() -> None:
    emb = LocalSemanticEmbedder(dim=1536)
    v1 = emb.embed("BCEA earnings threshold overtime excluded")
    v2 = emb.embed("BCEA earnings threshold excludes overtime pay")
    v3 = emb.embed("steel-toe safety boots high-visibility vest")

    assert len(v1) == 1536
    norm = math.sqrt(sum(x * x for x in v1))
    assert abs(norm - 1.0) < 1e-6

    sim_close = sum(a * b for a, b in zip(v1, v2, strict=True))
    sim_far = sum(a * b for a, b in zip(v1, v3, strict=True))
    assert sim_close > sim_far


def test_rrf_boosts_chunks_present_in_both_rankings() -> None:
    def mk(cid: str) -> CandidateChunk:
        return CandidateChunk(
            chunk_id=cid,
            doc_id="d",
            tenant_id=None,
            source_title="t",
            section_ref="s",
            effective_from=date(2026, 3, 1),
            effective_to=None,
            document_version="v1",
            content="text",
        )

    lex = [mk("a"), mk("b"), mk("c")]
    vec = [mk("b"), mk("d"), mk("a")]
    fused = reciprocal_rank_fusion(lex, vec, k=60)
    assert fused[0].chunk_id in ("a", "b")
    assert fused[0].rrf_score > fused[2].rrf_score


def test_cross_encoder_reranker_prefers_exact_statutory_code() -> None:
    reranker = CrossEncoderReranker()
    c_target = CandidateChunk(
        chunk_id="bcea_s6_3_v2026",
        doc_id="doc_bcea_2026",
        tenant_id=None,
        source_title="BCEA",
        section_ref="BCEA s6(3) / GN 7384",
        effective_from=date(2026, 5, 1),
        effective_to=None,
        document_version="2026.05",
        content=(
            "Effective 1 May 2026, the BCEA earnings threshold is R269,600.90 per annum. "
            "Overtime payments are excluded from earnings."
        ),
    )
    c_noise = CandidateChunk(
        chunk_id="log_hr_2026_uniform",
        doc_id="doc_log_hr_2026",
        tenant_id="tenant_logistics_za",
        source_title="HR",
        section_ref="Uniform",
        effective_from=date(2026, 3, 1),
        effective_to=None,
        document_version="v2026",
        content="Issues one pair of steel-toe safety boots and two vests per year.",
    )
    ranked = reranker.rerank(
        "What is the BCEA earnings threshold and does OT count?",
        [c_noise, c_target],
        top_k=2,
    )
    assert ranked[0][0].chunk_id == "bcea_s6_3_v2026"
    assert ranked[0][1] > ranked[1][1]


def test_sql_acl_and_temporal_where_clause() -> None:
    both = build_acl_date_where_clause(apply_temporal_filter=True)
    assert "c.tenant_id IS NULL OR c.tenant_id = %(tenant_id)s" in both
    assert "c.effective_from <= %(incident_date)s" in both
    assert "c.effective_to IS NULL OR c.effective_to >= %(incident_date)s" in both

    acl_only = build_acl_date_where_clause(apply_temporal_filter=False)
    assert "c.tenant_id IS NULL OR c.tenant_id = %(tenant_id)s" in acl_only
    assert "effective_from" not in acl_only
