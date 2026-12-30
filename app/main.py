"""API FastAPI do orquestrador LangGraph."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app import db
from app.graph import answer_query


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        conn = db.connect()
        try:
            db.ensure_schema(conn)
        finally:
            conn.close()
    except Exception:  # noqa: BLE001 - /health reporta o estado do banco
        pass
    yield


app = FastAPI(title="Enterprise Agentic AI Platform", version="0.1.0", lifespan=lifespan)


class AskRequest(BaseModel):
    query: str = Field(min_length=3)


@app.get("/health")
def health() -> dict:
    try:
        conn = db.connect()
        try:
            db.ensure_schema(conn)
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM document_sections")
                count = cur.fetchone()[0]
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"banco indisponível: {exc}") from exc
    return {"status": "ok", "sections": count}


@app.post("/ask")
def ask(request: AskRequest) -> dict:
    return answer_query(request.query)
