"""Measure end-to-end HTTP latency of POST /api/chat against a running backend, plus ingestion time.

Usage (backend running on 127.0.0.1:8310 with the seeded demo data):
    backend/.venv/bin/python tools/benchmark.py --base http://127.0.0.1:8310 --rounds 5 --out docs/benchmark-latest.json
Each round sends every question of sample-data/eval/questions.json once, as the question's user.
"""
from __future__ import annotations

import argparse
import json
import platform
import statistics
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]


def pct(values: list[float], p: float) -> float:
    s = sorted(values)
    return round(s[min(len(s) - 1, int(p * len(s)))], 2)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8310")
    ap.add_argument("--rounds", type=int, default=5)
    ap.add_argument("--out")
    a = ap.parse_args()
    qs = json.loads((ROOT / "sample-data/eval/questions.json").read_text())["questions"]
    client_ms, server_ms, errors = [], [], 0
    with httpx.Client(base_url=a.base, timeout=30) as c:
        c.post("/api/chat", json={"message": "warm up question"}, headers={"X-Demo-User": qs[0]["user"]})
        for _ in range(a.rounds):
            for q in qs:
                t0 = time.perf_counter()
                r = c.post("/api/chat", json={"message": q["question"]}, headers={"X-Demo-User": q["user"]})
                dt = (time.perf_counter() - t0) * 1000
                if r.status_code != 200:
                    errors += 1
                    continue
                client_ms.append(dt)
                server_ms.append(r.json()["message"]["latency_ms"])
        cfg = c.get("/api/config").json()
    out = {
        "measured_at": time.strftime("%Y-%m-%d %H:%M:%S %Z"),
        "machine": f"{platform.system()} {platform.machine()}, Python {platform.python_version()}",
        "config": {k: cfg[k] for k in ("answer_engine", "embeddings", "vector_store", "top_k")},
        "requests": len(client_ms), "errors": errors,
        "http_latency_ms": {"p50": pct(client_ms, .5), "p95": pct(client_ms, .95), "max": round(max(client_ms), 2),
                            "mean": round(statistics.mean(client_ms), 2)},
        "server_pipeline_latency_ms": {"p50": pct(server_ms, .5), "p95": pct(server_ms, .95)},
    }
    print(json.dumps(out, indent=2))
    if a.out:
        Path(a.out).write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
