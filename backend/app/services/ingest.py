"""Document ingestion: parse -> chunk -> flag injection -> store (PostgreSQL) -> index (Qdrant)."""
from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import ACL, Chunk, Document, Role
from .chunking import chunk_text
from .embeddings import Embedder
from .guard import is_suspicious
from .parsing import parse_document
from .vector_store import VectorStore, VectorStoreUnavailable

log = logging.getLogger("rag.ingest")
FAMILY_RX = re.compile(r"^[a-z0-9][a-z0-9-]{1,79}$")


class IngestError(ValueError):
    pass


@dataclass
class IngestResult:
    document: Document
    created: bool
    index_status: str  # "indexed" | "pending" (vector store unavailable; run scripts/reindex.py)
    superseded_id: int | None = None


def slugify(title: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return (s or "document")[:80]


def index_document(store: VectorStore, embedder: Embedder, doc: Document) -> None:
    role_ids = sorted({a.role_id for a in doc.acl})
    vecs = embedder.embed([f"{doc.title}. {c.section}. {c.text}" for c in doc.chunks])
    store.upsert([(c.id, v, {"document_id": doc.id, "role_ids": role_ids, "is_current": doc.is_current})
                  for c, v in zip(doc.chunks, vecs)])


def ingest(session: Session, store: VectorStore | None, embedder: Embedder, *, filename: str, data: bytes,
           title: str, family_key: str | None, role_names: list[str], classification: str = "internal",
           effective_date: str | None = None, uploaded_by_id: int | None = None) -> IngestResult:
    mime, text = parse_document(filename, data)
    family = family_key or slugify(title)
    if not FAMILY_RX.match(family):
        raise IngestError("family_key must be lowercase letters, digits and hyphens (2-80 chars)")
    roles = session.scalars(select(Role).where(Role.name.in_(role_names))).all()
    missing = set(role_names) - {r.name for r in roles}
    if missing:
        raise IngestError(f"Unknown role(s): {', '.join(sorted(missing))}")
    if not roles:
        raise IngestError("At least one role must be granted access")

    digest = hashlib.sha256(text.encode()).hexdigest()
    existing = session.scalar(select(Document).where(Document.family_key == family, Document.content_hash == digest))
    if existing:  # idempotent re-upload of identical content
        return IngestResult(existing, False, "indexed")

    prev = session.scalar(select(Document).where(Document.family_key == family, Document.is_current.is_(True)))
    version = (session.scalar(select(func.max(Document.version)).where(Document.family_key == family)) or 0) + 1
    if prev:
        prev.is_current = False
        session.flush()

    spans = chunk_text(text)
    doc = Document(family_key=family, title=title.strip()[:200], version=version, is_current=True,
                   effective_date=effective_date, classification=classification, source_filename=filename[:200],
                   mime_type=mime, content_hash=digest, char_count=len(text), uploaded_by_id=uploaded_by_id)
    flags = 0
    for sp in spans:
        flagged = is_suspicious(sp.text)
        flags += int(flagged)
        doc.chunks.append(Chunk(ordinal=sp.ordinal, section=sp.section, text=sp.text, char_start=sp.char_start,
                                char_end=sp.char_end, injection_flagged=flagged))
    doc.injection_flags = flags
    for r in roles:
        doc.acl.append(ACL(role_id=r.id, permission="read"))
    session.add(doc)
    session.flush()
    if prev:
        prev.superseded_by_id = doc.id
    session.commit()

    status = "indexed"
    if store is None:
        status = "pending"
    else:
        try:
            index_document(store, embedder, doc)
            if prev:
                store.set_payload([c.id for c in prev.chunks], {"is_current": False})
        except (VectorStoreUnavailable, RuntimeError) as exc:
            log.warning("indexing deferred for document %s: %s", doc.id, type(exc).__name__)
            status = "pending"
    return IngestResult(doc, True, status, prev.id if prev else None)


def reindex_all(session: Session, store: VectorStore, embedder: Embedder) -> int:
    store.recreate()
    n = 0
    for doc in session.scalars(select(Document).order_by(Document.id)).unique():
        index_document(store, embedder, doc)
        n += len(doc.chunks)
    return n
