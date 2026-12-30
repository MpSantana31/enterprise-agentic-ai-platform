"""Registro de auditoria das execuções do orquestrador."""

from __future__ import annotations

from psycopg.types.json import Jsonb

from app import db


def record_event(
    *,
    query: str,
    category: str | None,
    behavior: str | None,
    cited_sources: list[str],
    retrieved_sources: list[str],
    approval_status: str | None,
    guardrail_flags: list[str],
    trace: list[dict],
) -> int:
    conn = db.connect()
    try:
        db.ensure_schema(conn)
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO audit_log
                    (query, category, behavior, cited_sources, retrieved_sources,
                     approval_status, guardrail_flags, trace)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    query,
                    category,
                    behavior,
                    Jsonb(cited_sources),
                    Jsonb(retrieved_sources),
                    approval_status,
                    Jsonb(guardrail_flags),
                    Jsonb(trace),
                ),
            )
            event_id = cur.fetchone()[0]
        conn.commit()
    finally:
        conn.close()
    return int(event_id)
