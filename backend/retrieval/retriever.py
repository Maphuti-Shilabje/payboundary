import re
from datetime import date
from typing import Literal

import psycopg
from pydantic import BaseModel

from backend.retrieval.embeddings import Embedder, LocalSemanticEmbedder, format_pgvector
from backend.retrieval.reranker import CandidateChunk, CrossEncoderReranker, Reranker

_QUERY_TOKEN_RE = re.compile(r"[a-zA-Z0-9]+")
_TS_STOP = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "at",
        "be",
        "for",
        "in",
        "is",
        "of",
        "on",
        "or",
        "the",
        "to",
        "what",
        "when",
        "where",
        "i",
        "my",
    }
)


class PolicyCitation(BaseModel):
    chunk_id: str
    doc_id: str
    source_title: str
    section_ref: str
    effective_from: date
    effective_to: date | None = None
    document_version: str
    rerank_score: float
    excerpt: str


def _or_tsquery(query: str) -> str:
    tokens: list[str] = []
    for raw in _QUERY_TOKEN_RE.findall(query):
        tok = raw.lower()
        if tok in _TS_STOP:
            continue
        tokens.append(tok)
        if tok == "ot":
            tokens.append("overtime")
    if not tokens:
        tokens = [t.lower() for t in _QUERY_TOKEN_RE.findall(query)]
    return " | ".join(dict.fromkeys(tokens)) if tokens else "policy"


def reciprocal_rank_fusion(
    *ranked_lists: list[CandidateChunk],
    k: int = 60,
) -> list[CandidateChunk]:
    """Fuse multiple ranked candidate lists via Reciprocal Rank Fusion."""
    scores: dict[str, float] = {}
    by_id: dict[str, CandidateChunk] = {}

    for ranking in ranked_lists:
        for rank, cand in enumerate(ranking, start=1):
            scores[cand.chunk_id] = scores.get(cand.chunk_id, 0.0) + (1.0 / (k + rank))
            if cand.chunk_id not in by_id or cand.vector_score > by_id[cand.chunk_id].vector_score:
                by_id[cand.chunk_id] = cand

    fused: list[CandidateChunk] = []
    for chunk_id, rrf in scores.items():
        base = by_id[chunk_id]
        fused.append(
            CandidateChunk(
                chunk_id=base.chunk_id,
                doc_id=base.doc_id,
                tenant_id=base.tenant_id,
                source_title=base.source_title,
                section_ref=base.section_ref,
                effective_from=base.effective_from,
                effective_to=base.effective_to,
                document_version=base.document_version,
                content=base.content,
                rrf_score=rrf,
                vector_score=base.vector_score,
            )
        )
    fused.sort(key=lambda c: (-c.rrf_score, c.chunk_id))
    return fused


def build_acl_date_where_clause(*, apply_temporal_filter: bool) -> str:
    """Return mandatory SQL tenant ACL clause plus optional effective-date filter."""
    clause = "(c.tenant_id IS NULL OR c.tenant_id = %(tenant_id)s)"
    if apply_temporal_filter:
        clause += (
            " AND c.effective_from <= %(incident_date)s"
            " AND (c.effective_to IS NULL OR c.effective_to >= %(incident_date)s)"
        )
    return clause


def _row_to_candidate(row: tuple, *, vector_score: float = 0.0) -> CandidateChunk:
    return CandidateChunk(
        chunk_id=row[0],
        doc_id=row[1],
        tenant_id=row[2],
        source_title=row[3],
        section_ref=row[4],
        effective_from=row[5],
        effective_to=row[6],
        document_version=row[7],
        content=row[8],
        vector_score=vector_score,
    )


class HybridPolicyRetriever:
    """Postgres tsvector BM25 + pgvector HNSW + RRF + Cross-Encoder retriever."""

    def __init__(
        self,
        conn: psycopg.Connection,
        *,
        embedder: Embedder | None = None,
        reranker: Reranker | None = None,
        candidate_k: int = 20,
    ) -> None:
        self._conn = conn
        self._embedder = embedder or LocalSemanticEmbedder(dim=1536)
        self._reranker = reranker or CrossEncoderReranker()
        self._candidate_k = candidate_k

    def _query_lexical(
        self,
        query: str,
        *,
        tenant_id: str,
        incident_date: date,
        apply_temporal_filter: bool,
    ) -> list[CandidateChunk]:
        where_sql = build_acl_date_where_clause(apply_temporal_filter=apply_temporal_filter)
        or_q = _or_tsquery(query)
        sql = f"""
            SELECT
                c.chunk_id, c.doc_id, c.tenant_id, d.source_title, c.section_ref,
                c.effective_from, c.effective_to, d.document_version, c.content,
                ts_rank_cd(
                    c.content_tsv,
                    to_tsquery('english', %(or_query)s)
                ) AS bm25_score
            FROM policy_chunks c
            JOIN policy_documents d ON d.doc_id = c.doc_id
            WHERE {where_sql}
              AND c.content_tsv @@ to_tsquery('english', %(or_query)s)
            ORDER BY bm25_score DESC, c.chunk_id ASC
            LIMIT %(limit)s
        """
        params = {
            "tenant_id": tenant_id,
            "incident_date": incident_date,
            "or_query": or_q,
            "limit": self._candidate_k,
        }
        with self._conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
        return [_row_to_candidate(row) for row in rows]

    def _query_vector(
        self,
        query: str,
        *,
        tenant_id: str,
        incident_date: date,
        apply_temporal_filter: bool,
        limit: int,
    ) -> list[CandidateChunk]:
        where_sql = build_acl_date_where_clause(apply_temporal_filter=apply_temporal_filter)
        vec_literal = format_pgvector(self._embedder.embed(query))
        sql = f"""
            SELECT
                c.chunk_id, c.doc_id, c.tenant_id, d.source_title, c.section_ref,
                c.effective_from, c.effective_to, d.document_version, c.content,
                1.0 - (c.embedding <=> %(vec)s::vector) AS cosine_sim
            FROM policy_chunks c
            JOIN policy_documents d ON d.doc_id = c.doc_id
            WHERE {where_sql}
              AND c.embedding IS NOT NULL
            ORDER BY c.embedding <=> %(vec)s::vector ASC, c.chunk_id ASC
            LIMIT %(limit)s
        """
        params = {
            "tenant_id": tenant_id,
            "incident_date": incident_date,
            "vec": vec_literal,
            "limit": limit,
        }
        with self._conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
        return [_row_to_candidate(row, vector_score=float(row[9])) for row in rows]

    def search(
        self,
        query: str,
        *,
        tenant_id: str,
        incident_date: date,
        top_k: int = 5,
        mode: Literal["hybrid", "dense_only"] = "hybrid",
        apply_temporal_filter: bool = True,
    ) -> list[PolicyCitation]:
        if mode == "dense_only":
            vec_hits = self._query_vector(
                query,
                tenant_id=tenant_id,
                incident_date=incident_date,
                apply_temporal_filter=apply_temporal_filter,
                limit=top_k,
            )
            return [
                PolicyCitation(
                    chunk_id=c.chunk_id,
                    doc_id=c.doc_id,
                    source_title=c.source_title,
                    section_ref=c.section_ref,
                    effective_from=c.effective_from,
                    effective_to=c.effective_to,
                    document_version=c.document_version,
                    rerank_score=round(c.vector_score, 6),
                    excerpt=c.content,
                )
                for c in vec_hits
            ]

        lex_hits = self._query_lexical(
            query,
            tenant_id=tenant_id,
            incident_date=incident_date,
            apply_temporal_filter=apply_temporal_filter,
        )
        vec_hits = self._query_vector(
            query,
            tenant_id=tenant_id,
            incident_date=incident_date,
            apply_temporal_filter=apply_temporal_filter,
            limit=self._candidate_k,
        )
        fused = reciprocal_rank_fusion(lex_hits, vec_hits, k=60)
        reranked = self._reranker.rerank(query, fused, top_k=top_k)
        return [
            PolicyCitation(
                chunk_id=c.chunk_id,
                doc_id=c.doc_id,
                source_title=c.source_title,
                section_ref=c.section_ref,
                effective_from=c.effective_from,
                effective_to=c.effective_to,
                document_version=c.document_version,
                rerank_score=score,
                excerpt=c.content,
            )
            for c, score in reranked
        ]
