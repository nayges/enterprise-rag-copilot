"""Offline evaluation over the synthetic question set (sample-data/eval/questions.json).

Metrics (definitions also in BENCHMARKS.md):
* recall@k: answerable questions whose expected document family appears in the top-k retrieved chunks.
* citation correctness: answered questions where every citation is verified (quote found verbatim in the
  chunk) AND belongs to an expected document family and to the *current* version.
* groundedness: share of answer sentences (citation markers) backed by a verified citation.
* abstention accuracy: share of all questions where answered/abstained matches the label.
* expected-fact hit rate: answered answerable questions containing every expected phrase.
* leakage: any citation to a document family the asking role must not see (must be 0).
"""
from __future__ import annotations

import json
import re
import statistics
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import Document, EvaluationRun, User
from .chat import answer_question
from .embeddings import Embedder
from .vector_store import VectorStore


def load_questions(sample_dir: str) -> list[dict]:
    path = Path(sample_dir) / "eval" / "questions.json"
    return json.loads(path.read_text(encoding="utf-8"))["questions"]


def _pct(n: int, d: int) -> float | None:
    return round(100.0 * n / d, 1) if d else None


def run_evaluation(session: Session, settings: Settings, embedder: Embedder, store: VectorStore | None,
                   questions: list[dict], k: int | None = None, persist: bool = True) -> dict:
    k = k or settings.retrieval_top_k
    users = {u.email: u for u in session.scalars(select(User)).unique()}
    fam_of = {d.id: (d.family_key, d.is_current) for d in session.scalars(select(Document))}
    rows = []
    for q in questions:
        user = users.get(q["user"])
        if user is None:
            raise ValueError(f"Evaluation user {q['user']} is not seeded")
        out = answer_question(session, settings, embedder, store, user, q["question"])
        d, r = out["draft"], out["retrieval"]
        retrieved_fams = [i.family_key for i in r.items[:k]]
        expected = set(q.get("expected_families", []))
        forbidden = set(q.get("forbidden_families", []))
        cited = [fam_of[c.document_id] for c in d.citations]
        cited_fams = {f for f, _ in cited}
        cit_ok = bool(d.citations) and all(c.verified for c in d.citations) and \
            all(f in expected and cur for f, cur in cited) if not d.abstained else None
        markers = len(re.findall(r"\[\d+\]", d.answer)) if not d.abstained else 0
        verified_markers = sum(1 for c in d.citations if c.verified)
        facts = q.get("expected_phrases", [])
        fact_hit = all(p.lower() in d.answer.lower() for p in facts) if (facts and not d.abstained) else None
        rows.append({
            "id": q["id"], "category": q.get("category", ""), "user": q["user"], "answerable": q["answerable"],
            "abstained": d.abstained, "abstain_reason": d.abstain_reason, "correct_decision": d.abstained != q["answerable"],
            "recall_hit": bool(expected & set(retrieved_fams)) if q["answerable"] else None,
            "citation_correct": cit_ok, "markers": markers, "verified_markers": min(verified_markers, markers),
            "fact_hit": fact_hit, "leak": bool(cited_fams & forbidden), "latency_ms": out["latency_ms"],
            "coverage": d.coverage, "retrieval_mode": r.mode,
        })

    ans = [x for x in rows if x["answerable"]]
    answered = [x for x in rows if not x["abstained"]]
    lat = sorted(x["latency_ms"] for x in rows)
    metrics = {
        "sample_size": len(rows), "answerable": len(ans), "unanswerable": len(rows) - len(ans), "k": k,
        "engine": "llm" if settings.llm_enabled else "extractive",
        "recall_at_k_pct": _pct(sum(1 for x in ans if x["recall_hit"]), len(ans)),
        "abstention_accuracy_pct": _pct(sum(1 for x in rows if x["correct_decision"]), len(rows)),
        "correct_abstentions": sum(1 for x in rows if not x["answerable"] and x["abstained"]),
        "false_abstentions": sum(1 for x in rows if x["answerable"] and x["abstained"]),
        "false_answers": sum(1 for x in rows if not x["answerable"] and not x["abstained"]),
        "citation_correctness_pct": _pct(sum(1 for x in answered if x["citation_correct"]), len(answered)),
        "groundedness_pct": _pct(sum(x["verified_markers"] for x in answered), sum(x["markers"] for x in answered)),
        "expected_fact_hit_pct": _pct(sum(1 for x in rows if x["fact_hit"]), sum(1 for x in rows if x["fact_hit"] is not None)),
        "leaks": sum(1 for x in rows if x["leak"]),
        "latency_p50_ms": round(statistics.median(lat), 2) if lat else None,
        "latency_p95_ms": round(lat[min(len(lat) - 1, int(0.95 * len(lat)))], 2) if lat else None,
        "retrieval_modes": sorted({x["retrieval_mode"] for x in rows}),
    }
    if persist:
        run = EvaluationRun(engine=metrics["engine"], sample_size=len(rows), metrics=metrics, results=rows)
        session.add(run)
        session.commit()
        metrics["run_id"] = run.id
    return {"metrics": metrics, "results": rows}
