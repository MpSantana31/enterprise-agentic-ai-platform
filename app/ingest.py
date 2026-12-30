"""Ingestão do corpus sintético no PostgreSQL + pgvector.

Uso: python3 -m app.ingest
"""

from __future__ import annotations

from app import corpus, db
from app.embeddings import embed_texts, vector_literal


def embed_input(section: dict) -> str:
    return f"{section['doc_title']} — {section['heading']}\n{section['content']}"


def ingest() -> int:
    sections = corpus.load_sections()
    vectors = embed_texts([embed_input(section) for section in sections])
    conn = db.connect()
    try:
        db.ensure_schema(conn)
        with conn.cursor() as cur:
            cur.execute("TRUNCATE document_sections")
            for section, vector in zip(sections, vectors):
                cur.execute(
                    """
                    INSERT INTO document_sections (source, doc_id, doc_title, heading, content, embedding)
                    VALUES (%s, %s, %s, %s, %s, %s::vector)
                    """,
                    (
                        section["source"],
                        section["doc_id"],
                        section["doc_title"],
                        section["heading"],
                        section["content"],
                        vector_literal(vector),
                    ),
                )
        conn.commit()
    finally:
        conn.close()
    return len(sections)


if __name__ == "__main__":
    count = ingest()
    print(f"ingeridos {count} trechos de {len(corpus.load_sections())} seções")
