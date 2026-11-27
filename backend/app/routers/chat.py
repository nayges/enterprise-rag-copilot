from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import deps
from ..config import Settings, get_settings
from ..db import get_session
from ..models import Citation, Conversation, Feedback, IdempotencyRecord, Message, User
from ..schemas import (ChatIn, ChatOut, CitationDetail, ConversationDetail, ConversationOut, FeedbackIn, FeedbackOut,
                       VersionNote)
from ..security import current_user
from ..services.chat import ask
from ..services.vector_store import VectorStoreUnavailable
from .common import can_read, message_out

router = APIRouter(prefix="/api", tags=["chat"])


@router.post("/chat", response_model=ChatOut, summary="Ask a question; returns a cited answer or an abstention")
def chat(body: ChatIn, idempotency_key: str | None = Header(default=None, max_length=100),
         user: User = Depends(current_user), settings: Settings = Depends(get_settings),
         session: Session = Depends(get_session)):
    if idempotency_key:
        rec = session.scalar(select(IdempotencyRecord).where(IdempotencyRecord.key == idempotency_key,
                                                             IdempotencyRecord.user_id == user.id,
                                                             IdempotencyRecord.endpoint == "chat"))
        if rec:
            return JSONResponse(rec.response, status_code=rec.status_code, headers={"Idempotent-Replay": "true"})
    try:
        store = deps.vector_store()
    except VectorStoreUnavailable:
        store = None
    conv, msg, out = ask(session, settings, deps.embedder(), store, user, body.message, body.conversation_id)
    session.refresh(msg)
    result = ChatOut(conversation_id=conv.id, message=message_out(session, msg, user.id),
                     version_notes=[VersionNote(**v) for v in out["version_notes"]], notes=out["notes"],
                     query_flagged=out["query_flagged"])
    if idempotency_key:
        session.add(IdempotencyRecord(key=idempotency_key, user_id=user.id, endpoint="chat", status_code=200,
                                      response=result.model_dump(mode="json")))
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
    return result


@router.get("/conversations", response_model=list[ConversationOut])
def conversations(user: User = Depends(current_user), session: Session = Depends(get_session)):
    rows = session.execute(
        select(Conversation, func.count(Message.id)).outerjoin(Message).where(Conversation.user_id == user.id)
        .group_by(Conversation.id).order_by(Conversation.id.desc()).limit(50)).all()
    return [ConversationOut(id=c.id, title=c.title, created_at=c.created_at, message_count=n) for c, n in rows]


@router.get("/conversations/{conv_id}", response_model=ConversationDetail)
def conversation(conv_id: int, user: User = Depends(current_user), session: Session = Depends(get_session)):
    c = session.get(Conversation, conv_id)
    if c is None or c.user_id != user.id:
        raise HTTPException(404, "Conversation not found")
    return ConversationDetail(id=c.id, title=c.title, created_at=c.created_at,
                              messages=[message_out(session, m, user.id) for m in c.messages])


@router.get("/citations/{citation_id}", response_model=CitationDetail, summary="Citation with its full source chunk")
def citation(citation_id: int, user: User = Depends(current_user), session: Session = Depends(get_session)):
    c = session.get(Citation, citation_id)
    # Only the conversation owner (or an admin) may open it, and only while the role can still read the document.
    if c is None:
        raise HTTPException(404, "Citation not found")
    owner_id = c.message.conversation.user_id
    if not (user.role.is_admin or (owner_id == user.id and can_read(session, user, c.document_id))):
        raise HTTPException(404, "Citation not found")
    d = c.document
    return CitationDetail(id=c.id, rank=c.rank, chunk_id=c.chunk_id, document_id=d.id, document_title=d.title,
                          document_version=d.version, section=c.chunk.section, quote=c.quote, verified=c.verified,
                          score=c.score, chunk_text=c.chunk.text, quote_start=c.quote_start, quote_end=c.quote_end,
                          family_key=d.family_key, is_current=d.is_current, effective_date=d.effective_date)


@router.post("/feedback", response_model=FeedbackOut, summary="Rate an answer (idempotent: one rating per user and message)")
def feedback(body: FeedbackIn, user: User = Depends(current_user), session: Session = Depends(get_session)):
    m = session.get(Message, body.message_id)
    if m is None or m.sender != "assistant" or m.conversation.user_id != user.id:
        raise HTTPException(404, "Message not found")
    fb = session.scalar(select(Feedback).where(Feedback.message_id == m.id, Feedback.user_id == user.id))
    updated = fb is not None
    if fb is None:
        fb = Feedback(message_id=m.id, user_id=user.id, rating=body.rating)
        session.add(fb)
    fb.rating, fb.reason, fb.comment = body.rating, body.reason, (body.comment or None)
    session.commit()
    return FeedbackOut(id=fb.id, message_id=m.id, rating=fb.rating, reason=fb.reason, comment=fb.comment, updated=updated)
