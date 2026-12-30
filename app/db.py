"""PostgreSQL + pgvector: conexão e schema."""

from __future__ import annotations

import psycopg

from app import config


def connect() -> psycopg.Connection:
    return psycopg.connect(config.database_url(), connect_timeout=5)


def ensure_schema(conn: psycopg.Connection) -> None:
    with conn.cursor() as cur:
        cur.execute("CREATE EXTENSION IF NOT EXISTS vector")
        cur.execute(
            f"""
            CREATE TABLE IF NOT EXISTS document_sections (
                source TEXT PRIMARY KEY,
                doc_id TEXT NOT NULL,
                doc_title TEXT NOT NULL,
                heading TEXT NOT NULL,
                content TEXT NOT NULL,
                embedding vector({config.EMBEDDING_DIM}) NOT NULL
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_log (
                id BIGSERIAL PRIMARY KEY,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                query TEXT NOT NULL,
                category TEXT,
                behavior TEXT,
                cited_sources JSONB,
                retrieved_sources JSONB,
                approval_status TEXT,
                guardrail_flags JSONB,
                trace JSONB
            )
            """
        )
    conn.commit()
