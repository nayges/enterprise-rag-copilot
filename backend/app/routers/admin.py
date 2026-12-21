from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import Integer, cast, func, select
from sqlalchemy.orm import Session

from .. import deps
from ..config import Settings, get_settings
from ..db import get_session
from ..models import Chunk, Citation, Conversation, Document, EvaluationRun, Feedback, Message, Role, User, utcnow
from ..security import require_admin
from ..services.eval_report import build_report, report_csv
from ..services.evaluation import load_questions, run_evaluation
from ..services.ingest import reindex_all
from ..services.vector_store import VectorStoreUnavailable

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/usage", summary="Usage dashboard metrics computed from stored records")
def usage(days: int = 14, admin: User = Depends(require_admin), session: Session = Depends(get_session)):
    days = max(1, min(days, 90))
    A = Message.sender == "assistant"
    total = session.scalar(select(func.count()).where(A)) or 0
    abstained = session.scalar(select(func.count()).where(A, Message.abstained.is_(True))) or 0
    lat = sorted(x for x in session.scalars(select(Message.latency_ms).where(A, Message.latency_ms.is_not(None))))
    fb_pos = session.scalar(select(func.count()).where(Feedback.rating == 1)) or 0
    fb_neg = session.scalar(select(func.count()).where(Feedback.rating == -1)) or 0
    since = utcnow() - timedelta(days=days)
    day = func.date_trunc("day", Message.created_at)
    per_day = session.execute(
        select(day, func.count(), func.sum(cast(Message.abstained, Integer))).where(A, Message.created_at >= since)
        .group_by(day).order_by(day)).all()
    per_role = session.execute(
        select(Role.name, func.count(Message.id), func.sum(cast(Message.abstained, Integer)))
        .join(User, User.role_id == Role.id).join(Conversation, Conversation.user_id == User.id)
        .join(Message, Message.conversation_id == Conversation.id).where(A).group_by(Role.name).order_by(Role.name)).all()
    top_docs = session.execute(
        select(Document.title, Document.version, func.count(Citation.id)).join(Citation, Citation.document_id == Document.id)
        .group_by(Document.id).order_by(func.count(Citation.id).desc()).limit(8)).all()
    reasons = session.execute(select(Message.abstain_reason, func.count()).where(A, Message.abstained.is_(True))
                              .group_by(Message.abstain_reason)).all()
    fb_reasons = session.execute(select(Feedback.reason, func.count()).group_by(Feedback.reason)).all()
    cits = session.scalar(select(func.count(Citation.id))) or 0
    cits_ok = session.scalar(select(func.count(Citation.id)).where(Citation.verified.is_(True))) or 0
    return {
        "totals": {
            "questions": total, "abstained": abstained,
            "abstention_rate_pct": round(100 * abstained / total, 1) if total else None,
            "avg_latency_ms": round(sum(lat) / len(lat), 1) if lat else None,
            "p95_latency_ms": round(lat[min(len(lat) - 1, int(0.95 * len(lat)))], 1) if lat else None,
            "feedback_positive": fb_pos, "feedback_negative": fb_neg,
            "satisfaction_pct": round(100 * fb_pos / (fb_pos + fb_neg), 1) if (fb_pos + fb_neg) else None,
            "citations": cits, "citations_verified_pct": round(100 * cits_ok / cits, 1) if cits else None,
            "documents_current": session.scalar(select(func.count()).where(Document.is_current.is_(True))) or 0,
            "document_versions": session.scalar(select(func.count(Document.id))) or 0,
            "chunks": session.scalar(select(func.count(Chunk.id))) or 0,
            "flagged_chunks": session.scalar(select(func.count()).where(Chunk.injection_flagged.is_(True))) or 0,
            "users": session.scalar(select(func.count(User.id))) or 0,
            "flagged_questions": session.scalar(select(func.count()).where(Message.query_flagged.is_(True))) or 0,
        },
        "per_day": [{"day": d.date().isoformat(), "questions": n, "abstained": int(a or 0)} for d, n, a in per_day],
        "per_role": [{"role": r, "questions": n, "abstained": int(a or 0)} for r, n, a in per_role],
        "top_documents": [{"title": f"{t} (v{v})", "citations": n} for t, v, n in top_docs],
        "abstain_reasons": [{"reason": r or "unknown", "count": n} for r, n in reasons],
        "feedback_reasons": [{"reason": r or "none", "count": n} for r, n in fb_reasons],
        "provenance": "All values are computed from rows in the PostgreSQL database at request time.",
    }


@router.post("/evaluations", summary="Run the synthetic evaluation set and store the result")
def run_eval(admin: User = Depends(require_admin), settings: Settings = Depends(get_settings),
             session: Session = Depends(get_session)):
    try:
        qs = load_questions(settings.sample_data_dir)
    except FileNotFoundError as exc:
        raise HTTPException(404, "Evaluation set not found") from exc
    try:
        store = deps.vector_store()
    except VectorStoreUnavailable:
        store = None
    try:
        return run_evaluation(session, settings, deps.embedder(), store, qs)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/evaluations/latest", summary="Most recent stored evaluation run")
def latest_eval(admin: User = Depends(require_admin), session: Session = Depends(get_session)):
    run = session.scalar(select(EvaluationRun).order_by(EvaluationRun.id.desc()).limit(1))
    if run is None:
        raise HTTPException(404, "No evaluation has been run yet")
    return {"id": run.id, "created_at": run.created_at, "engine": run.engine, "metrics": run.metrics, "results": run.results}


@router.post("/reindex", summary="Rebuild the Qdrant index from PostgreSQL")
def reindex(admin: User = Depends(require_admin), session: Session = Depends(get_session)):
    try:
        n = reindex_all(session, deps.vector_store(), deps.embedder())
    except VectorStoreUnavailable as exc:
        raise HTTPException(503, "Vector store unavailable") from exc
    return {"indexed_chunks": n}


def _latest_run(session: Session) -> EvaluationRun:
    run = session.scalar(select(EvaluationRun).order_by(EvaluationRun.id.desc()).limit(1))
    if run is None:
        raise HTTPException(404, "No evaluation has been run yet")
    return run


@router.get("/evaluations/report", summary="Benchmark report (JSON) of the latest stored evaluation run")
def evaluation_report(admin: User = Depends(require_admin), session: Session = Depends(get_session)):
    run = _latest_run(session)
    return build_report(run.id, run.created_at, run.engine, run.metrics, run.results)


@router.get("/evaluations/report.csv", summary="Per-question results (CSV) of the latest stored evaluation run",
            response_class=Response)
def evaluation_report_csv(admin: User = Depends(require_admin), session: Session = Depends(get_session)):
    run = _latest_run(session)
    return Response(
        content=report_csv(run.results),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="evaluation-run-{run.id}.csv"'},
    )
