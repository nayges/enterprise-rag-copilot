from sqlalchemy import create_engine, inspect, text

from app import deps
from app.config import get_settings
from app.migrate import downgrade_base, upgrade
from app.services.evaluation import load_questions, run_evaluation


def test_question_set_shape():
    qs = load_questions(get_settings().sample_data_dir)
    assert len(qs) == 40 and len({q["id"] for q in qs}) == 40
    assert sum(q["answerable"] for q in qs) == 28
    cats = {q["category"] for q in qs}
    assert {"cross_role_denied", "cross_role_allowed", "out_of_corpus", "injection", "version_conflict"} <= cats


def test_evaluation_metrics_are_computed_from_runs(session):
    st = get_settings()
    res = run_evaluation(session, st, deps.embedder(), deps.vector_store(), load_questions(st.sample_data_dir), persist=False)
    m = res["metrics"]
    assert m["sample_size"] == 40 and len(res["results"]) == 40
    assert m["leaks"] == 0 and m["false_answers"] == 0
    # regression floor (the measured values are recorded in BENCHMARKS.md)
    assert m["recall_at_k_pct"] >= 90 and m["abstention_accuracy_pct"] >= 85 and m["citation_correctness_pct"] >= 90


def test_migrations_upgrade_downgrade_cycle():
    url = get_settings().database_url
    eng = create_engine(url)
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA IF EXISTS mig_check CASCADE"))
        c.execute(text("CREATE SCHEMA mig_check"))
    scoped = url + ("&" if "?" in url else "?") + "options=-csearch_path%3Dmig_check"
    try:
        upgrade(scoped)
        tables = set(inspect(create_engine(scoped)).get_table_names(schema="mig_check"))
        assert {"users", "roles", "documents", "chunks", "acl", "conversations", "messages", "citations", "feedback"} <= tables
        downgrade_base(scoped)
        left = set(inspect(create_engine(scoped)).get_table_names(schema="mig_check"))
        assert left <= {"alembic_version"}
    finally:
        with eng.begin() as c:
            c.execute(text("DROP SCHEMA IF EXISTS mig_check CASCADE"))
