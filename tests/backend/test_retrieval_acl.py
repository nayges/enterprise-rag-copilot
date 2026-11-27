from sqlalchemy import select

from app import deps
from app.config import get_settings
from app.models import Chunk, Document, Role, User
from app.services.answer import generate
from app.services.retrieval import hybrid_search, lexical_search
from app.services.vector_store import VectorStoreUnavailable


def _user(session, email):
    return session.scalar(select(User).where(User.email == email))


def _families(res):
    return {i.family_key for i in res.items}


def test_lexical_leg_respects_acl(session):
    emp = _user(session, "alex.employee@lakeshore.example")
    hr = _user(session, "priya.hr@lakeshore.example")
    comp_chunks = set(session.scalars(select(Chunk.id).join(Document).where(Document.family_key == "compensation-bands")))
    q = "salary band Senior Data Engineer"
    assert not comp_chunks & {c for c, _ in lexical_search(session, q, [emp.role_id], 50)}
    assert comp_chunks & {c for c, _ in lexical_search(session, q, [hr.role_id], 50)}


def test_vector_leg_respects_acl(session):
    emp = _user(session, "alex.employee@lakeshore.example")
    comp_chunks = set(session.scalars(select(Chunk.id).join(Document).where(Document.family_key == "compensation-bands")))
    vec = deps.embedder().embed(["salary band Senior Data Engineer"])[0]
    assert not comp_chunks & {c for c, _ in deps.vector_store().search(vec, [emp.role_id], 100)}


def test_superseded_versions_are_not_retrieved(session):
    emp = _user(session, "alex.employee@lakeshore.example")
    res = hybrid_search(session, get_settings(), deps.embedder(), deps.vector_store(), "paid vacation days per year", [emp.role_id])
    assert res.mode == "hybrid"
    for item in res.items:
        assert session.get(Document, item.document_id).is_current
    assert all("15 days" not in i.text for i in res.items)


def test_stale_vector_payload_is_caught_by_postgres_recheck(session, seeded):
    emp = _user(session, "alex.employee@lakeshore.example")
    comp = list(session.scalars(select(Chunk.id).join(Document).where(Document.family_key == "compensation-bands")))
    # Simulate a stale index that wrongly grants every role access to the restricted chunks.
    all_roles = list(session.scalars(select(Role.id)))
    deps.vector_store().set_payload(comp, {"role_ids": all_roles})
    res = hybrid_search(session, get_settings(), deps.embedder(), deps.vector_store(), "salary band Senior Data Engineer", [emp.role_id])
    assert "compensation-bands" not in _families(res)
    assert any("ACL re-check" in n for n in res.notes)


class _DownStore:
    backend = "down"

    def search(self, *a, **k):
        raise VectorStoreUnavailable("ConnectError")


def test_vector_store_outage_falls_back_to_lexical(session):
    emp = _user(session, "alex.employee@lakeshore.example")
    res = hybrid_search(session, get_settings(), deps.embedder(), _DownStore(), "paid vacation days", [emp.role_id])
    assert res.mode == "lexical-only" and res.items and "unavailable" in res.notes[0]
    res2 = hybrid_search(session, get_settings(), deps.embedder(), None, "paid vacation days", [emp.role_id])
    assert res2.mode == "lexical-only"


def test_generate_answers_current_version_and_abstains_cross_role(session):
    st = get_settings()
    emp = _user(session, "alex.employee@lakeshore.example")
    res = hybrid_search(session, st, deps.embedder(), deps.vector_store(), "How many vacation days per year?", [emp.role_id])
    d = generate(session, "How many vacation days per year?", res.items, [emp.role_id], st)
    assert not d.abstained and "20 days" in d.answer and "15 days" not in d.answer
    q = "What is the salary band for a Senior Data Engineer?"
    res = hybrid_search(session, st, deps.embedder(), deps.vector_store(), q, [emp.role_id])
    d = generate(session, q, res.items, [emp.role_id], st)
    assert d.abstained and "118,000" not in d.answer


def test_empty_query_terms(session):
    emp = _user(session, "alex.employee@lakeshore.example")
    res = hybrid_search(session, get_settings(), deps.embedder(), deps.vector_store(), "what is the", [emp.role_id])
    d = generate(session, "what is the", res.items, [emp.role_id], get_settings())
    assert d.abstained
