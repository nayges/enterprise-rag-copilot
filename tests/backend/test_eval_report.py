"""Evaluation & benchmark export: JSON report and per-question CSV of the latest stored run."""
import csv
import io

import pytest
from sqlalchemy import delete

from app.models import EvaluationRun
from app.services.eval_report import CSV_COLUMNS, build_report, category_breakdown, latency_stats, report_csv

from conftest import ADMIN, EMP, HR


def _row(qid, cat, answerable=True, abstained=False, recall=True, cit=True, leak=False, lat=10.0):
    return {"id": qid, "category": cat, "user": "u@example.com", "answerable": answerable, "abstained": abstained,
            "abstain_reason": "insufficient_evidence_coverage" if abstained else None,
            "correct_decision": abstained != answerable, "recall_hit": recall if answerable else None,
            "citation_correct": cit if not abstained else None, "markers": 0 if abstained else 1,
            "verified_markers": 0 if abstained else 1, "fact_hit": None, "leak": leak, "latency_ms": lat,
            "coverage": 0.8, "retrieval_mode": "hybrid"}


ROWS = [
    _row("q01", "policy", lat=5.0),
    _row("q02", "policy", abstained=True, lat=7.0),          # false abstention
    _row("q03", "out_of_corpus", answerable=False, abstained=True, lat=9.0),
    _row("q04", "out_of_corpus", answerable=False, abstained=False, lat=20.0),  # false answer
    _row("q05", "policy", cit=False, lat=11.0),              # incorrect citation
]


def test_latency_stats_empty_and_values():
    assert latency_stats([])["count"] == 0 and latency_stats([])["p95_ms"] is None
    s = latency_stats([5.0, 1.0, 3.0])
    assert s == {"count": 3, "min_ms": 1.0, "mean_ms": 3.0, "p50_ms": 3.0, "p95_ms": 5.0, "max_ms": 5.0}


def test_category_breakdown_counts():
    cats = {c["category"]: c for c in category_breakdown(ROWS)}
    assert cats["policy"]["questions"] == 3 and cats["policy"]["answerable"] == 3
    assert cats["policy"]["correct_decisions"] == 2
    assert cats["policy"]["decision_accuracy_pct"] == 66.7
    assert cats["policy"]["citation_correctness_pct"] == 50.0  # q01 ok, q05 bad (q02 abstained)
    assert cats["out_of_corpus"]["recall_at_k_pct"] is None
    assert cats["out_of_corpus"]["decision_accuracy_pct"] == 50.0


def test_build_report_failures_and_latency_split():
    rep = build_report(7, None, "extractive", {"sample_size": 5, "k": 6, "recall_at_k_pct": 100.0}, ROWS)
    assert rep["run"]["id"] == 7 and rep["run"]["created_at"] is None and rep["run"]["k"] == 6
    assert rep["headline_metrics"]["recall_at_k_pct"] == 100.0
    issues = {(f["id"], f["issue"]) for f in rep["failures"]}
    assert issues == {("q02", "false_abstention"), ("q04", "false_answer"), ("q05", "incorrect_citation")}
    lb = rep["latency_breakdown_ms"]
    assert lb["overall"]["count"] == 5 and lb["answered"]["count"] == 3 and lb["abstained"]["count"] == 2
    assert len(rep["questions"]) == 5


def test_build_report_lists_leaks():
    rep = build_report(1, None, "extractive", {}, [_row("q09", "cross_role_denied", answerable=False, leak=True)])
    assert {"id": "q09", "category": "cross_role_denied", "issue": "cross_role_leak"} in rep["failures"]
    assert rep["failures"][0]["issue"] == "false_answer"


def test_report_csv_columns_and_formula_guard():
    rows = ROWS + [_row("=cmd", "+policy")]
    text = report_csv(rows)
    parsed = list(csv.DictReader(io.StringIO(text)))
    assert list(parsed[0].keys()) == CSV_COLUMNS
    assert len(parsed) == 6
    assert parsed[1]["abstained"] == "true" and parsed[1]["recall_hit"] == "true"
    assert parsed[2]["recall_hit"] == ""  # unanswerable: recall not applicable
    assert parsed[0]["abstain_reason"] == ""
    assert parsed[5]["id"] == "'=cmd" and parsed[5]["category"] == "'+policy"


@pytest.fixture
def no_runs(session):
    session.execute(delete(EvaluationRun))
    session.commit()
    yield
    session.execute(delete(EvaluationRun))
    session.commit()


def test_report_endpoints_404_before_any_run(client, no_runs):
    assert client.get("/api/admin/evaluations/report", headers=ADMIN).status_code == 404
    assert client.get("/api/admin/evaluations/report.csv", headers=ADMIN).status_code == 404


def test_report_endpoints_admin_only(client):
    for h in (EMP, HR):
        assert client.get("/api/admin/evaluations/report", headers=h).status_code == 403
        assert client.get("/api/admin/evaluations/report.csv", headers=h).status_code == 403
    assert client.get("/api/admin/evaluations/report").status_code == 401


def test_report_matches_latest_stored_run(client):
    run = client.post("/api/admin/evaluations", headers=ADMIN).json()
    latest = client.get("/api/admin/evaluations/latest", headers=ADMIN).json()
    rep = client.get("/api/admin/evaluations/report", headers=ADMIN)
    assert rep.status_code == 200
    body = rep.json()
    assert body["run"]["id"] == latest["id"] == run["metrics"]["run_id"]
    assert body["run"]["sample_size"] == 40 and len(body["questions"]) == 40
    for k in ("recall_at_k_pct", "citation_correctness_pct", "abstention_accuracy_pct", "leaks"):
        assert body["headline_metrics"][k] == latest["metrics"][k]
    assert body["latency_breakdown_ms"]["overall"]["count"] == 40
    assert sum(c["questions"] for c in body["by_category"]) == 40
    assert body["headline_metrics"]["leaks"] == 0
    assert sum(1 for f in body["failures"] if f["issue"] == "false_abstention") == \
        latest["metrics"]["false_abstentions"]


def test_report_csv_download(client):
    client.post("/api/admin/evaluations", headers=ADMIN)
    latest = client.get("/api/admin/evaluations/latest", headers=ADMIN).json()
    r = client.get("/api/admin/evaluations/report.csv", headers=ADMIN)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert r.headers["content-disposition"] == f'attachment; filename="evaluation-run-{latest["id"]}.csv"'
    parsed = list(csv.DictReader(io.StringIO(r.text)))
    assert len(parsed) == 40 and [p["id"] for p in parsed] == [x["id"] for x in latest["results"]]
