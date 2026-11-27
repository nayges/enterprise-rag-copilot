"""Qdrant vector index (derived from PostgreSQL; can be rebuilt at any time with `scripts/reindex.py`).

Every point carries `role_ids` and `is_current` payloads so the ACL and version filter is applied
*inside* the vector search, before any candidate leaves the store.
"""
from __future__ import annotations

import logging
import threading

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from ..config import Settings

log = logging.getLogger("rag.vector")

_lock = threading.Lock()
_clients: dict[str, QdrantClient] = {}


class VectorStoreUnavailable(RuntimeError):
    pass


class VectorStore:
    def __init__(self, settings: Settings, dim: int):
        self.collection = settings.qdrant_collection
        self.dim = dim
        key = settings.qdrant_url or f"path:{settings.qdrant_path}"
        with _lock:
            if key not in _clients:
                if settings.qdrant_url:
                    _clients[key] = QdrantClient(url=settings.qdrant_url, timeout=int(settings.qdrant_timeout_seconds), prefer_grpc=False)
                elif settings.qdrant_path == ":memory:":
                    _clients[key] = QdrantClient(location=":memory:")
                else:
                    _clients[key] = QdrantClient(path=settings.qdrant_path)
            self.client = _clients[key]
        self.backend = "qdrant-server" if settings.qdrant_url else "qdrant-embedded"

    def _call(self, fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception as exc:  # network errors, timeouts, server errors
            log.warning("vector store error: %s", type(exc).__name__)
            raise VectorStoreUnavailable(type(exc).__name__) from exc

    def ensure_collection(self) -> None:
        def _ensure():
            if not self.client.collection_exists(self.collection):
                self.client.create_collection(self.collection, vectors_config=qm.VectorParams(size=self.dim, distance=qm.Distance.COSINE))
                for field, schema in (("role_ids", qm.PayloadSchemaType.INTEGER), ("is_current", qm.PayloadSchemaType.BOOL)):
                    try:
                        self.client.create_payload_index(self.collection, field, field_schema=schema)
                    except Exception:  # embedded mode ignores payload indexes
                        pass
        self._call(_ensure)

    def recreate(self) -> None:
        def _recreate():
            if self.client.collection_exists(self.collection):
                self.client.delete_collection(self.collection)
        self._call(_recreate)
        self.ensure_collection()

    def count(self) -> int:
        return self._call(lambda: self.client.count(self.collection, exact=True).count)

    def upsert(self, points: list[tuple[int, list[float], dict]]) -> None:
        if not points:
            return
        self.ensure_collection()
        self._call(self.client.upsert, self.collection,
                   points=[qm.PointStruct(id=pid, vector=vec, payload=payload) for pid, vec, payload in points], wait=True)

    def set_payload(self, point_ids: list[int], payload: dict) -> None:
        if point_ids:
            self._call(self.client.set_payload, self.collection, payload=payload, points=point_ids, wait=True)

    def delete(self, point_ids: list[int]) -> None:
        if point_ids:
            self._call(self.client.delete, self.collection, points_selector=qm.PointIdsList(points=point_ids), wait=True)

    def search(self, vector: list[float], role_ids: list[int], limit: int) -> list[tuple[int, float]]:
        flt = qm.Filter(must=[
            qm.FieldCondition(key="role_ids", match=qm.MatchAny(any=role_ids)),
            qm.FieldCondition(key="is_current", match=qm.MatchValue(value=True)),
        ])
        res = self._call(self.client.query_points, self.collection, query=vector, query_filter=flt, limit=limit, with_payload=False)
        return [(int(p.id), float(p.score)) for p in res.points]


def reset_clients() -> None:
    with _lock:
        for c in _clients.values():
            try:
                c.close()
            except Exception:
                pass
        _clients.clear()
