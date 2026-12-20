import os

import psycopg

from backend.retrieval.corpus import CORPUS_CHUNKS, CORPUS_DOCUMENTS
from backend.retrieval.embeddings import Embedder, LocalSemanticEmbedder, format_pgvector


def ingest_corpus(
    conn: psycopg.Connection,
    embedder: Embedder | None = None,
) -> int:
    """Idempotently upsert all policy documents, chunks, and 1536-dim embeddings."""
    emb = embedder or LocalSemanticEmbedder(dim=1536)
    with conn.cursor() as cur:
        for doc in CORPUS_DOCUMENTS:
            cur.execute(
                """
                INSERT INTO policy_documents (
                    doc_id, tenant_id, source_title, doc_type,
                    document_version, effective_from, effective_to
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (doc_id) DO UPDATE SET
                    tenant_id = EXCLUDED.tenant_id,
                    source_title = EXCLUDED.source_title,
                    doc_type = EXCLUDED.doc_type,
                    document_version = EXCLUDED.document_version,
                    effective_from = EXCLUDED.effective_from,
                    effective_to = EXCLUDED.effective_to
                """,
                (
                    doc.doc_id,
                    doc.tenant_id,
                    doc.source_title,
                    doc.doc_type,
                    doc.document_version,
                    doc.effective_from,
                    doc.effective_to,
                ),
            )

        for chunk in CORPUS_CHUNKS:
            embed_text = f"{chunk.section_ref} {chunk.content}"
            vec_literal = format_pgvector(emb.embed(embed_text))
            cur.execute(
                """
                INSERT INTO policy_chunks (
                    chunk_id, doc_id, tenant_id, section_ref,
                    effective_from, effective_to, content, embedding
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s::vector)
                ON CONFLICT (chunk_id) DO UPDATE SET
                    doc_id = EXCLUDED.doc_id,
                    tenant_id = EXCLUDED.tenant_id,
                    section_ref = EXCLUDED.section_ref,
                    effective_from = EXCLUDED.effective_from,
                    effective_to = EXCLUDED.effective_to,
                    content = EXCLUDED.content,
                    embedding = EXCLUDED.embedding
                """,
                (
                    chunk.chunk_id,
                    chunk.doc_id,
                    chunk.tenant_id,
                    chunk.section_ref,
                    chunk.effective_from,
                    chunk.effective_to,
                    chunk.content,
                    vec_literal,
                ),
            )
    conn.commit()
    return len(CORPUS_CHUNKS)


def main() -> None:
    db_url = os.environ.get("DATABASE_URL")
    if not db_url:
        raise SystemExit("DATABASE_URL is not set")
    with psycopg.connect(db_url) as conn:
        count = ingest_corpus(conn)
    print(f"Ingested {count} policy chunks with 1536-dim embeddings.")


if __name__ == "__main__":
    main()
