from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .. import deps
from ..config import Settings, get_settings
from ..db import get_session
from ..models import User
from ..schemas import UserOut
from ..security import current_user

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health(session: Session = Depends(get_session)):
    session.execute(text("select 1"))
    return {"status": "ok"}


@router.get("/config")
def config(settings: Settings = Depends(get_settings)):
    """Public, non-secret runtime configuration so the UI can label demo/simulated components."""
    try:
        vector_status = "ok"
        deps.vector_store().ensure_collection()
    except Exception:
        vector_status = "unavailable"
    return {
        "app_name": settings.app_name,
        "mode": settings.app_mode,
        "answer_engine": "llm (openai-compatible)" if settings.llm_enabled else "extractive (deterministic, no LLM)",
        "embeddings": deps.embedder().name,
        "embeddings_label": "remote embeddings API" if settings.remote_embeddings_enabled
        else "local feature-hashing embeddings (lexical/sub-word, not a neural model)",
        "vector_store": deps.vector_store().backend,
        "vector_store_status": vector_status,
        "top_k": settings.retrieval_top_k,
        "min_query_coverage": settings.min_query_coverage,
    }


@router.get("/demo-users", response_model=list[UserOut])
def demo_users(settings: Settings = Depends(get_settings), session: Session = Depends(get_session)):
    if settings.app_mode != "demo":
        raise HTTPException(404, "Not available outside demo mode")
    return session.scalars(select(User).where(User.is_active.is_(True)).order_by(User.id)).unique().all()


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user
