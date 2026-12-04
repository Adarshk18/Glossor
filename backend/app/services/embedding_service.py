"""Text embeddings for ingestion (passages) and retrieval (queries).

Two providers, picked with EMBEDDING_PROVIDER:

- "openai": text-embedding-3-small through the OpenAI API (paid).
- "local":  a fastembed ONNX model on the CPU (free, no key). The model is
            downloaded once (~130 MB for bge-small) into backend/.cache.

Vectors from different providers live in different spaces and sizes, so
qdrant_service keeps them in separate collections.
"""

from __future__ import annotations

import threading
from functools import lru_cache

from app.config import BACKEND_ROOT, settings

EMBED_BATCH_SIZE = 64

_OPENAI_DIMENSIONS = {
    "text-embedding-3-small": 1536,
    "text-embedding-3-large": 3072,
    "text-embedding-ada-002": 1536,
}

_local_model = None
_local_lock = threading.Lock()


@lru_cache(maxsize=1)
def _openai_client():
    from openai import OpenAI

    return OpenAI(api_key=settings.OPENAI_API_KEY)


def _get_local_model():
    global _local_model
    if _local_model is None:
        with _local_lock:
            if _local_model is None:
                from fastembed import TextEmbedding

                _local_model = TextEmbedding(
                    model_name=settings.LOCAL_EMBEDDING_MODEL,
                    cache_dir=str(BACKEND_ROOT / ".cache" / "fastembed"),
                )
    return _local_model


def _openai_embed(texts: list[str]) -> list[list[float]]:
    embeddings: list[list[float]] = []
    for start in range(0, len(texts), EMBED_BATCH_SIZE):
        batch = texts[start : start + EMBED_BATCH_SIZE]
        response = _openai_client().embeddings.create(
            model=settings.OPENAI_EMBEDDING_MODEL,
            input=batch,
        )
        embeddings.extend(item.embedding for item in response.data)
    return embeddings


@lru_cache(maxsize=1)
def embedding_dimensions() -> int:
    """Vector size for the configured provider (loads the local model)."""
    if settings.EMBEDDING_PROVIDER == "local":
        probe = next(iter(_get_local_model().passage_embed(["dimension probe"])))
        return len(probe)
    return _OPENAI_DIMENSIONS.get(settings.OPENAI_EMBEDDING_MODEL, 1536)


def embed_query(text: str) -> list[float]:
    """Embed a search query (bge models prefix queries with an instruction)."""
    if settings.EMBEDDING_PROVIDER == "local":
        vector = next(iter(_get_local_model().query_embed(text)))
        return vector.tolist()
    return _openai_embed([text])[0]


def embed_texts_batch(texts: list[str]) -> list[list[float]]:
    """Embed document passages for storage."""
    if not texts:
        return []
    if settings.EMBEDDING_PROVIDER == "local":
        return [
            vector.tolist()
            for vector in _get_local_model().passage_embed(
                texts, batch_size=EMBED_BATCH_SIZE
            )
        ]
    return _openai_embed(texts)
