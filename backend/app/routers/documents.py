from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import deps
from ..config import Settings, get_settings
from ..db import get_session
from ..models import ACL, Document, Role, User
from ..schemas import AclUpdate, ChunkOut, DocumentOut, IngestOut
from ..security import current_user, require_admin
from ..services.ingest import IngestError, ingest
from ..services.parsing import ParseError
from ..services.vector_store import VectorStoreUnavailable
from .common import can_read, doc_out

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.post("", response_model=IngestOut, status_code=201,
             summary="Upload and ingest a document (new document or new version of an existing family)")
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(..., min_length=3, max_length=200),
    roles: str = Form(..., description="Comma-separated role names allowed to read this document"),
    family_key: str | None = Form(default=None, max_length=80),
    classification: str = Form(default="internal", pattern="^(public|internal|confidential|restricted)$"),
    effective_date: str | None = Form(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    admin: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
    session: Session = Depends(get_session),
):
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(413, f"File exceeds {settings.max_upload_bytes} bytes")
    role_names = [r.strip() for r in roles.split(",") if r.strip()]
    try:
        store = deps.vector_store()
    except VectorStoreUnavailable:
        store = None
    try:
        res = ingest(session, store, deps.embedder(), filename=file.filename or "upload.txt", data=data, title=title,
                     family_key=family_key or None, role_names=role_names, classification=classification,
                     effective_date=effective_date, uploaded_by_id=admin.id)
    except (ParseError, IngestError) as exc:
        session.rollback()
        raise HTTPException(422, str(exc)) from exc
    return IngestOut(document=doc_out(res.document), created=res.created, index_status=res.index_status,
                     superseded_id=res.superseded_id)


@router.get("", response_model=list[DocumentOut], summary="List documents visible to the caller")
def list_documents(include_superseded: bool = False, user: User = Depends(current_user), session: Session = Depends(get_session)):
    q = select(Document).order_by(Document.family_key, Document.version.desc())
    if not include_superseded:
        q = q.where(Document.is_current.is_(True))
    if not user.role.is_admin:
        q = q.where(Document.id.in_(select(ACL.document_id).where(ACL.role_id == user.role_id)))
    return [doc_out(d) for d in session.scalars(q).unique()]


def _get_readable(session: Session, user: User, doc_id: int) -> Document:
    d = session.get(Document, doc_id)
    # 404 (not 403) so users cannot probe which restricted documents exist.
    if d is None or not (user.role.is_admin or can_read(session, user, doc_id)):
        raise HTTPException(404, "Document not found")
    return d


@router.get("/{doc_id}", response_model=DocumentOut)
def get_document(doc_id: int, user: User = Depends(current_user), session: Session = Depends(get_session)):
    return doc_out(_get_readable(session, user, doc_id))


@router.get("/{doc_id}/versions", response_model=list[DocumentOut], summary="All versions of the document family")
def versions(doc_id: int, user: User = Depends(current_user), session: Session = Depends(get_session)):
    d = _get_readable(session, user, doc_id)
    docs = session.scalars(select(Document).where(Document.family_key == d.family_key).order_by(Document.version.desc())).unique()
    return [doc_out(x) for x in docs if user.role.is_admin or can_read(session, user, x.id)]


@router.get("/{doc_id}/chunks", response_model=list[ChunkOut])
def chunks(doc_id: int, user: User = Depends(current_user), session: Session = Depends(get_session)):
    return _get_readable(session, user, doc_id).chunks


@router.put("/{doc_id}/acl", response_model=DocumentOut, summary="Replace the roles allowed to read this document version")
def update_acl(doc_id: int, body: AclUpdate, admin: User = Depends(require_admin), session: Session = Depends(get_session)):
    d = session.get(Document, doc_id)
    if d is None:
        raise HTTPException(404, "Document not found")
    names = sorted(set(body.roles))
    roles = session.scalars(select(Role).where(Role.name.in_(names))).all()
    if len(roles) != len(names):
        raise HTTPException(422, "Unknown role in list")
    d.acl.clear()
    session.flush()
    for r in roles:
        d.acl.append(ACL(role_id=r.id, permission="read"))
    session.commit()
    session.refresh(d)
    try:  # keep the vector payload in sync; retrieval re-checks PostgreSQL anyway
        deps.vector_store().set_payload([c.id for c in d.chunks], {"role_ids": sorted(r.id for r in roles)})
    except VectorStoreUnavailable:
        pass
    return doc_out(d)
