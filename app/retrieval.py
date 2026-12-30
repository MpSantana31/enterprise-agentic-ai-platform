"""Recuperação vetorial no pgvector (similaridade de cosseno)."""

from __future__ import annotations

from app import config, db
from app.embeddings import embed_text, vector_literal


def retrieve(query: str, k: int | None = None) -> list[dict]:
    k = k or config.rag_top_k()
    query_vector = vector_literal(embed_text(query))
    conn = db.connect()
    try:
        db.ensure_schema(conn)
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT source, doc_id, doc_title, heading, content,
                       1 - (embedding <=> %s::vector) AS score
                FROM document_sections
                ORDER BY embedding <=> %s::vector
                LIMIT %s
                """,
                (query_vector, query_vector, k),
            )
            rows = cur.fetchall()
    finally:
        conn.close()
    return [
        {
            "source": row[0],
            "doc_id": row[1],
            "doc_title": row[2],
            "heading": row[3],
            "content": row[4],
            "score": round(float(row[5]), 6),
        }
        for row in rows
    ]
