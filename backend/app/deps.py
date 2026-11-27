"""Process-wide adapters (embedder, vector store) built from settings."""
from __future__ import annotations

from functools import lru_cache

from .config import get_settings
from .services.embeddings import Embedder, get_embedder
from .services.vector_store import VectorStore


@lru_cache
def embedder() -> Embedder:
    return get_embedder(get_settings())


@lru_cache
def vector_store() -> VectorStore:
    return VectorStore(get_settings(), embedder().dim)


def reset() -> None:
    embedder.cache_clear()
    vector_store.cache_clear()
