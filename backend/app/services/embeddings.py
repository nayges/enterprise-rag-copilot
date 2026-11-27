"""Embedding adapters.

`HashingEmbedder` is a *local, deterministic* feature-hashing embedder (signed hashing of stemmed
unigrams, bigrams and character 4-grams, L2-normalised). It needs no model download or API key,
which makes demo mode and CI reproducible. It is NOT a neural semantic model: it captures lexical
and sub-word similarity only. `OpenAICompatibleEmbedder` is an optional remote adapter.
"""
from __future__ import annotations

import hashlib
import math
import time
from typing import Protocol

import httpx

from ..config import Settings
from .textutil import content_terms


class Embedder(Protocol):
    name: str
    dim: int

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashingEmbedder:
    def __init__(self, dim: int = 512):
        self.dim = dim
        self.name = f"hashing-{dim}"

    def _features(self, text: str) -> dict[str, float]:
        terms = content_terms(text)
        feats: dict[str, float] = {}
        for t in terms:
            feats["u:" + t] = feats.get("u:" + t, 0.0) + 1.0
            padded = f"#{t}#"
            for i in range(max(1, len(padded) - 3)):
                g = "c:" + padded[i:i + 4]
                feats[g] = feats.get(g, 0.0) + 0.25
        for a, b in zip(terms, terms[1:]):
            feats[f"b:{a}_{b}"] = feats.get(f"b:{a}_{b}", 0.0) + 0.5
        return feats

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for text in texts:
            vec = [0.0] * self.dim
            for feat, weight in self._features(text).items():
                h = int.from_bytes(hashlib.blake2b(feat.encode(), digest_size=8).digest(), "big")
                idx = h % self.dim
                sign = 1.0 if (h >> 63) & 1 else -1.0
                vec[idx] += sign * (1.0 + math.log(weight) if weight > 1 else weight)
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            out.append([v / norm for v in vec])
        return out


class EmbeddingError(RuntimeError):
    pass


class OpenAICompatibleEmbedder:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.dim = settings.embeddings_dim
        self.name = f"api:{settings.embeddings_model}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        key = self.settings.embeddings_api_key.get_secret_value() if self.settings.embeddings_api_key else ""
        last: Exception | None = None
        for attempt in range(self.settings.llm_max_retries + 1):
            try:
                r = httpx.post(
                    f"{self.settings.embeddings_base_url.rstrip('/')}/embeddings",
                    headers={"Authorization": f"Bearer {key}"},
                    json={"model": self.settings.embeddings_model, "input": texts, "dimensions": self.dim},
                    timeout=self.settings.llm_timeout_seconds,
                )
                r.raise_for_status()
                data = r.json()["data"]
                vecs = [d["embedding"] for d in sorted(data, key=lambda d: d["index"])]
                if len(vecs) != len(texts) or any(len(v) != self.dim for v in vecs):
                    raise EmbeddingError("Embedding response has unexpected shape")
                return vecs
            except (httpx.HTTPError, KeyError, ValueError, EmbeddingError) as exc:
                last = exc
                time.sleep(min(2 ** attempt * 0.5, 4))
        raise EmbeddingError(f"Embedding provider failed after retries: {type(last).__name__}")


def get_embedder(settings: Settings) -> Embedder:
    if settings.remote_embeddings_enabled:
        return OpenAICompatibleEmbedder(settings)
    return HashingEmbedder(settings.embeddings_dim)
