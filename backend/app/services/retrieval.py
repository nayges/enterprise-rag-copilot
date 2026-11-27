"""ACL-aware hybrid retrieval: PostgreSQL full-text (lexical) + Qdrant (vector), fused with RRF.

Access control is applied *before* ranking in both legs: the SQL query joins the ACL table and the
Qdrant query filters on `role_ids`. Results are then re-checked against PostgreSQL (defence in depth)
so a stale vector payload can never leak a chunk the user cannot read.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..config import Settings
from .embeddings import Embedder
from .textutil import STOPWORDS, tokens
from .vector_store import VectorStore, VectorStoreUnavailable

log = logging.getLogger("rag.retrieval")


@dataclass
class Retrieved:
    chunk_id: int
    document_id: int
    score: float
    lexical_rank: int | None = None
    vector_rank: int | None = None
    text: str = ""
    section: str = ""
    title: str = ""
    family_key: str = ""
    version: int = 0
    injection_flagged: bool = False


@dataclass
class RetrievalResult:
    items: list[Retrieved]
    mode: str
    notes: list[str] = field(default_factory=list)


def _ts_query(query: str) -> str | None:
    words = [w for w in tokens(query) if w not in STOPWORDS and len(w) > 1]
    words = [re.sub(r"[^a-z0-9]", "", w) for w in words]
    words = [w for w in dict.fromkeys(words) if w][:24]
    return " | ".join(words) if words else None


def lexical_search(session: Session, query: str, role_ids: list[int], limit: int) -> list[tuple[int, float]]:
    tsq = _ts_query(query)
    if not tsq:
        return []
    rows = session.execute(
        text(
            """
            SELECT c.id, ts_rank_cd(to_tsvector('english', c.text), q) AS rank
            FROM chunks c
            JOIN documents d ON d.id = c.document_id AND d.is_current
            CROSS JOIN to_tsquery('english', :tsq) q
            WHERE to_tsvector('english', c.text) @@ q
              AND EXISTS (SELECT 1 FROM acl a WHERE a.document_id = d.id AND a.role_id = ANY(:roles) AND a.permission = 'read')
            ORDER BY rank DESC, c.id
            LIMIT :limit
            """
        ),
        {"tsq": tsq, "roles": role_ids, "limit": limit},
    ).all()
    return [(int(r[0]), float(r[1])) for r in rows]


def hybrid_search(session: Session, settings: Settings, embedder: Embedder, store: VectorStore | None,
                  query: str, role_ids: list[int], top_k: int | None = None) -> RetrievalResult:
    top_k = top_k or settings.retrieval_top_k
    n = settings.retrieval_candidates
    notes: list[str] = []
    lex = lexical_search(session, query, role_ids, n)
    vec: list[tuple[int, float]] = []
    mode = "hybrid"
    if store is None:
        mode = "lexical-only"
        notes.append("Vector store not configured; lexical retrieval only.")
    else:
        try:
            vec = store.search(embedder.embed([query])[0], role_ids, n)
        except VectorStoreUnavailable:
            mode = "lexical-only"
            notes.append("Vector store unavailable; fell back to lexical retrieval only.")
        except Exception as exc:  # embedding provider failure
            mode = "lexical-only"
            notes.append(f"Embedding failed ({type(exc).__name__}); fell back to lexical retrieval only.")

    fused: dict[int, Retrieved] = {}
    for rank, (cid, _s) in enumerate(lex, start=1):
        r = fused.setdefault(cid, Retrieved(cid, 0, 0.0))
        r.lexical_rank = rank
        r.score += 1.0 / (settings.rrf_k + rank)
    for rank, (cid, _s) in enumerate(vec, start=1):
        r = fused.setdefault(cid, Retrieved(cid, 0, 0.0))
        r.vector_rank = rank
        r.score += 1.0 / (settings.rrf_k + rank)
    if not fused:
        return RetrievalResult([], mode, notes)

    # Defence in depth: re-verify ACL + current version in PostgreSQL and hydrate text.
    ids = list(fused)
    rows = session.execute(
        text(
            """
            SELECT c.id, c.document_id, c.text, c.section, c.injection_flagged, d.title, d.family_key, d.version
            FROM chunks c JOIN documents d ON d.id = c.document_id
            WHERE c.id = ANY(:ids) AND d.is_current
              AND EXISTS (SELECT 1 FROM acl a WHERE a.document_id = d.id AND a.role_id = ANY(:roles) AND a.permission = 'read')
            """
        ),
        {"ids": ids, "roles": role_ids},
    ).all()
    allowed = {int(r[0]): r for r in rows}
    dropped = len(ids) - len(allowed)
    if dropped:
        log.warning("dropped %d candidate(s) that failed the ACL re-check", dropped)
        notes.append(f"{dropped} candidate(s) removed by ACL re-check.")
    items = []
    for cid, r in fused.items():
        row = allowed.get(cid)
        if not row:
            continue
        r.document_id, r.text, r.section, r.injection_flagged = int(row[1]), row[2], row[3], bool(row[4])
        r.title, r.family_key, r.version = row[5], row[6], int(row[7])
        items.append(r)
    items.sort(key=lambda r: (-r.score, r.chunk_id))
    return RetrievalResult(items[:top_k], mode, notes)
