"""Chat orchestration: ACL-aware retrieval -> grounded answer -> citation verification -> persist."""
from __future__ import annotations

import hashlib
import logging
import time

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import Citation, Conversation, Document, Message, User
from .answer import generate
from .embeddings import Embedder
from .guard import is_suspicious
from .retrieval import hybrid_search
from .vector_store import VectorStore

log = logging.getLogger("rag.chat")


def version_notes(session: Session, family_keys: list[str]) -> list[dict]:
    notes = []
    for fk in dict.fromkeys(family_keys):
        docs = session.scalars(select(Document).where(Document.family_key == fk).order_by(Document.version)).all()
        current = next((d for d in docs if d.is_current), None)
        older = [d.version for d in docs if not d.is_current]
        if current and older:
            notes.append({"family_key": fk, "current_version": current.version,
                          "effective_date": current.effective_date, "superseded_versions": older})
    return notes


def answer_question(session: Session, settings: Settings, embedder: Embedder, store: VectorStore | None,
                    user: User, query: str) -> dict:
    """Pure question answering (no persistence). Used by the chat endpoint and the evaluator."""
    t0 = time.perf_counter()
    role_ids = [user.role_id]
    result = hybrid_search(session, settings, embedder, store, query, role_ids)
    draft = generate(session, query, result.items, role_ids, settings)
    latency = (time.perf_counter() - t0) * 1000
    cited_families = [i.family_key for c in draft.citations for i in result.items if i.chunk_id == c.chunk_id]
    return {"draft": draft, "retrieval": result, "latency_ms": round(latency, 2),
            "version_notes": version_notes(session, cited_families) if not draft.abstained else [],
            "query_flagged": is_suspicious(query)}


def ask(session: Session, settings: Settings, embedder: Embedder, store: VectorStore | None,
        user: User, query: str, conversation_id: int | None) -> tuple[Conversation, Message, dict]:
    if conversation_id is not None:
        conv = session.get(Conversation, conversation_id)
        if conv is None or conv.user_id != user.id:
            raise HTTPException(404, "Conversation not found")
    else:
        conv = Conversation(user_id=user.id, title=query[:80])
        session.add(conv)
        session.flush()
    out = answer_question(session, settings, embedder, store, user, query)
    draft, result = out["draft"], out["retrieval"]
    session.add(Message(conversation_id=conv.id, sender="user", content=query, query_flagged=out["query_flagged"]))
    msg = Message(conversation_id=conv.id, sender="assistant", content=draft.answer, abstained=draft.abstained,
                  abstain_reason=draft.abstain_reason, engine=draft.engine, retrieval_mode=result.mode,
                  latency_ms=out["latency_ms"], retrieved_chunk_ids=[i.chunk_id for i in result.items])
    for rank, c in enumerate(draft.citations, start=1):
        msg.citations.append(Citation(chunk_id=c.chunk_id, document_id=c.document_id, rank=rank, quote=c.quote,
                                      quote_start=c.quote_start, quote_end=c.quote_end, verified=c.verified, score=c.score))
    session.add(msg)
    session.commit()
    # Structured log without the question text (only a hash + length).
    log.info("chat", extra={"user_id": user.id, "q_sha": hashlib.sha256(query.encode()).hexdigest()[:12],
                            "q_len": len(query), "abstained": draft.abstained, "citations": len(draft.citations),
                            "latency_ms": out["latency_ms"], "mode": result.mode})
    out["notes"] = result.notes + draft.notes
    return conv, msg, out
