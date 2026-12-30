"""Configuração da aplicação (lida de variáveis de ambiente)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

PROMPTS_DIR = ROOT / "app" / "prompts"
CLASSIFY_PROMPT = PROMPTS_DIR / "classify_v1.txt"
ANALYSIS_PROMPT = PROMPTS_DIR / "analysis_v1.txt"

DEFAULT_DATABASE_URL = "postgresql://agentic:agentic@localhost:5433/agentic"
DEFAULT_LLM_BASE_URL = "https://api.openai.com/v1"
DEFAULT_LLM_MODEL = "gpt-4o-mini"
DEFAULT_EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
EMBEDDING_DIM = 384
DEFAULT_TOP_K = 5


def database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


def llm_base_url() -> str:
    return os.environ.get("LLM_BASE_URL") or os.environ.get("EVAL_LLM_BASE_URL") or DEFAULT_LLM_BASE_URL


def llm_model() -> str:
    return os.environ.get("LLM_MODEL") or DEFAULT_LLM_MODEL


def judge_model() -> str:
    return os.environ.get("EVAL_LLM_MODEL") or DEFAULT_LLM_MODEL


def judge_base_url() -> str:
    return os.environ.get("EVAL_LLM_BASE_URL") or llm_base_url()


def llm_api_key() -> str:
    api_key = (
        os.environ.get("LLM_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("EVAL_LLM_API_KEY")
        or os.environ.get("UNCENSOREDLABS_API_KEY")
    )
    if not api_key:
        raise RuntimeError("LLM_API_KEY, OPENAI_API_KEY, EVAL_LLM_API_KEY ou UNCENSOREDLABS_API_KEY não definida")
    return api_key


def judge_api_key() -> str:
    return os.environ.get("EVAL_LLM_API_KEY") or llm_api_key()


def embedding_model() -> str:
    return os.environ.get("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL)


def rag_top_k() -> int:
    return int(os.environ.get("RAG_TOP_K", str(DEFAULT_TOP_K)))
