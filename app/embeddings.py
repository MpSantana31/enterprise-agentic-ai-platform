"""Embeddings locais via fastembed (ONNX, sem GPU)."""

from __future__ import annotations

from functools import lru_cache

from fastembed import TextEmbedding

from app import config


@lru_cache(maxsize=1)
def _model() -> TextEmbedding:
    return TextEmbedding(model_name=config.embedding_model())


def embed_texts(texts: list[str]) -> list[list[float]]:
    return [list(map(float, vector)) for vector in _model().embed(texts)]


def embed_text(text: str) -> list[float]:
    return embed_texts([text])[0]


def vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(f"{value:.8f}" for value in vector) + "]"
