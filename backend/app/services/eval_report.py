"""Export the latest stored evaluation run as a JSON benchmark report or a per-question CSV.

The report is computed only from the stored run (evaluation_runs), so it never re-runs the pipeline and
always matches what the Evaluation page shows for that run.
"""
from __future__ import annotations

import csv
import io
import statistics
from datetime import datetime

REPORT_VERSION = "1.0"

CSV_COLUMNS = [
    "id", "category", "user", "answerable", "abstained", "abstain_reason", "correct_decision", "recall_hit",
    "citation_correct", "fact_hit", "leak", "coverage", "retrieval_mode", "latency_ms",
]

METRIC_DEFINITIONS = {
    "recall_at_k_pct": "Answerable questions with an expected document family in the top-k retrieved chunks.",
    "citation_correctness_pct": "Answered questions where every citation is verified verbatim, from an expected "
                                "document family and from the current version (citation faithfulness).",
    "groundedness_pct": "Share of answer sentence markers backed by a verified quote.",
    "abstention_accuracy_pct": "Questions where the answered/abstained decision matches the label.",
    "expected_fact_hit_pct": "Answered questions whose answer contains every expected phrase.",
    "leaks": "Citations to a document family the asking role must not see (target: 0).",
}


def percentile(values: list[float], p: float) -> float | None:
    """Percentile using the same index rule as the evaluation metrics (p95)."""
    if not values:
        return None
    s = sorted(values)
    return round(s[min(len(s) - 1, int(p * len(s)))], 2)


def latency_stats(values: list[float]) -> dict:
    if not values:
        return {"count": 0, "min_ms": None, "mean_ms": None, "p50_ms": None, "p95_ms": None, "max_ms": None}
    return {
        "count": len(values),
        "min_ms": round(min(values), 2),
        "mean_ms": round(statistics.fmean(values), 2),
        "p50_ms": round(statistics.median(values), 2),
        "p95_ms": percentile(values, 0.95),
        "max_ms": round(max(values), 2),
    }


def _pct(n: int, d: int) -> float | None:
    return round(100.0 * n / d, 1) if d else None


def category_breakdown(rows: list[dict]) -> list[dict]:
    out = []
    for cat in sorted({r.get("category") or "uncategorised" for r in rows}):
        group = [r for r in rows if (r.get("category") or "uncategorised") == cat]
        ans = [r for r in group if r["answerable"]]
        answered = [r for r in group if not r["abstained"]]
        out.append({
            "category": cat,
            "questions": len(group),
            "answerable": len(ans),
            "correct_decisions": sum(1 for r in group if r["correct_decision"]),
            "decision_accuracy_pct": _pct(sum(1 for r in group if r["correct_decision"]), len(group)),
            "recall_at_k_pct": _pct(sum(1 for r in ans if r["recall_hit"]), len(ans)),
            "citation_correctness_pct": _pct(sum(1 for r in answered if r["citation_correct"]), len(answered)),
            "leaks": sum(1 for r in group if r["leak"]),
            "latency": latency_stats([r["latency_ms"] for r in group if r.get("latency_ms") is not None]),
        })
    return out


def build_report(run_id: int, created_at: datetime | None, engine: str, metrics: dict, rows: list[dict]) -> dict:
    lats = [r["latency_ms"] for r in rows if r.get("latency_ms") is not None]
    answered = [r["latency_ms"] for r in rows if not r["abstained"] and r.get("latency_ms") is not None]
    abstained = [r["latency_ms"] for r in rows if r["abstained"] and r.get("latency_ms") is not None]
    failures = [
        {"id": r["id"], "category": r.get("category", ""),
         "issue": "false_abstention" if r["answerable"] else "false_answer"}
        for r in rows if not r["correct_decision"]
    ] + [
        {"id": r["id"], "category": r.get("category", ""), "issue": "incorrect_citation"}
        for r in rows if not r["abstained"] and r["citation_correct"] is False and r["correct_decision"]
    ] + [
        {"id": r["id"], "category": r.get("category", ""), "issue": "cross_role_leak"} for r in rows if r["leak"]
    ]
    return {
        "report_version": REPORT_VERSION,
        "run": {
            "id": run_id,
            "created_at": created_at.isoformat() if created_at else None,
            "engine": engine,
            "sample_size": metrics.get("sample_size", len(rows)),
            "k": metrics.get("k"),
            "retrieval_modes": metrics.get("retrieval_modes", []),
        },
        "headline_metrics": {k: metrics.get(k) for k in (
            "recall_at_k_pct", "citation_correctness_pct", "groundedness_pct", "abstention_accuracy_pct",
            "expected_fact_hit_pct", "leaks", "correct_abstentions", "false_abstentions", "false_answers")},
        "metric_definitions": METRIC_DEFINITIONS,
        "latency_breakdown_ms": {
            "overall": latency_stats(lats),
            "answered": latency_stats(answered),
            "abstained": latency_stats(abstained),
        },
        "by_category": category_breakdown(rows),
        "failures": failures,
        "questions": rows,
        "provenance": "Computed from the stored evaluation run in PostgreSQL; synthetic evaluation set.",
    }


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    s = str(v)
    # Neutralise spreadsheet formula injection in exported text.
    if s[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def report_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_COLUMNS)
    for r in rows:
        w.writerow([_cell(r.get(c)) for c in CSV_COLUMNS])
    return buf.getvalue()
