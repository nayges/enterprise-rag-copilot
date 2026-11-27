from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ACL, Citation, Document, Feedback, Message, User
from ..schemas import CitationOut, DocumentOut, MessageOut


def can_read(session: Session, user: User, document_id: int) -> bool:
    return session.scalar(select(ACL.id).where(ACL.document_id == document_id, ACL.role_id == user.role_id)) is not None


def doc_out(d: Document) -> DocumentOut:
    out = DocumentOut.model_validate(d)
    out.roles = sorted(a.role.name for a in d.acl)
    out.chunk_count = len(d.chunks)
    return out


def citation_out(c: Citation) -> CitationOut:
    return CitationOut(id=c.id, rank=c.rank, chunk_id=c.chunk_id, document_id=c.document_id,
                       document_title=c.document.title, document_version=c.document.version, section=c.chunk.section,
                       quote=c.quote, verified=c.verified, score=c.score)


def message_out(session: Session, m: Message, user_id: int) -> MessageOut:
    fb = session.scalar(select(Feedback.rating).where(Feedback.message_id == m.id, Feedback.user_id == user_id))
    return MessageOut(id=m.id, sender=m.sender, content=m.content, abstained=m.abstained, abstain_reason=m.abstain_reason,
                      engine=m.engine, retrieval_mode=m.retrieval_mode, latency_ms=m.latency_ms, created_at=m.created_at,
                      citations=[citation_out(c) for c in m.citations], feedback=fb)
