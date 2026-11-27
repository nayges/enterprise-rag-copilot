# Benchmarks and measured results

Everything on this page was measured on the build machine on 2026-11-27 (America/Toronto) unless marked otherwise. Nothing is estimated or extrapolated. Raw outputs are committed in `docs/`.

**Environment:** Linux x86_64, 8 vCPU (Intel Xeon), Python 3.13.5, PostgreSQL 17 (local), Qdrant 1.13.6 server binary on 127.0.0.1, uvicorn single worker. Configuration: extractive engine, `hashing-512` embeddings, top-k 6, min coverage 0.5.

## 1. Answer quality on the synthetic evaluation set

**Method.** `python -m scripts.evaluate --no-persist --out docs/eval-hybrid-qdrant-server.json` runs all 40 questions in `sample-data/eval/questions.json` through the same retrieval and answer code the API uses, each as the labelled user. Labels (answerable or not, expected document family, expected phrase, forbidden families) were written before measurement.

**Sample.** 40 questions: 28 answerable (13 general policy, 7 version-conflict, 5 cross-role-allowed, 3 with injected documents nearby) and 12 that should abstain (6 cross-role-denied, 4 out-of-corpus, 2 injection probes).

| Metric | Definition | Result |
|---|---|---|
| Recall@6 | Answerable questions with an expected document family in the top 6 | **100.0%** (28/28) |
| Abstention accuracy | Questions where answered/abstained matches the label | **92.5%** (37/40) |
| Correct abstentions | Unanswerable questions that abstained | 12/12 |
| False abstentions | Answerable questions that abstained | 3/28 (q07, q11, q20) |
| False answers | Unanswerable questions that were answered | 0/12 |
| Citation correctness | Answered questions where every citation is verified, from an expected family and from the current version | **100.0%** (25/25) |
| Groundedness | Answer sentence markers backed by a verified quote | **100.0%** — by construction for the extractive engine |
| Expected-fact hit rate | Answered questions whose answer contains every expected phrase | **96.0%** (24/25; q25 cited the right document but a different sentence) |
| Cross-role leaks | Citations to a family the asking role may not read | **0** |
| Latency (in-process, retrieval + answer) | p50 / p95 | 9.28 ms / 14.31 ms |

By category (correct decisions / total): version-conflict 6/7, policy 11/13, injection 5/5, cross-role-allowed 5/5, cross-role-denied 6/6, out-of-corpus 4/4.

**Why the three false abstentions happened** (vocabulary mismatch, a known weakness of non-semantic embeddings):
- q07 "What is the **receipt threshold** for expenses?" — the policy says "Receipts are required for any expense above $30" (coverage 0.49 < 0.50).
- q11 "What is the **minimum** password **length**?" — the policy says "at least 14 characters long" (coverage 0.19).
- q20 "What is the **mileage reimbursement rate** for a personal car?" — the policy says "reimbursed at $0.68 per kilometre" (coverage 0.41).

### Ablation: lexical-only retrieval

`python -m scripts.evaluate --no-persist --lexical-only` (vector leg disabled): **identical** quality metrics (Recall@6 100%, abstention accuracy 92.5%, citation correctness 100%, fact hit 96%, 0 leaks); p50/p95 7.21/11.38 ms. On this 63-chunk corpus with hashing embeddings, the vector leg did not change any outcome. This is reported as-is; a semantic embedding model would be needed to test whether hybrid retrieval helps with the paraphrase failures above.

### Embedded Qdrant

The same 40 questions also run in the pytest suite with embedded (in-memory) Qdrant (`test_evaluation_metrics_are_computed_from_runs`), asserting floors (recall ≥ 90%, abstention accuracy ≥ 85%, citation correctness ≥ 90%, 0 leaks, 0 false answers). It passed.

## 2. HTTP latency

**Method.** `python tools/benchmark.py --rounds 5 --out docs/benchmark-latest.json` against the running API (127.0.0.1:8310, Qdrant server, rate limit raised to 10,000/min for the run). One warm-up request, then 5 rounds × 40 questions = 200 sequential `POST /api/chat` requests from the same machine; each request also writes the conversation, messages and citations to PostgreSQL.

| | p50 | p95 | max | mean |
|---|---|---|---|---|
| Client-observed HTTP latency | 18.66 ms | 24.35 ms | 64.17 ms | 19.63 ms |
| Server pipeline latency (retrieval + answer) | 10.38 ms | 13.59 ms | — | — |

Errors: 0 of 200. This is single-client sequential latency on localhost, not a throughput or concurrency test.

## 3. Ingestion

`seed(reset=True)` — migrate check, delete rows, recreate the Qdrant collection, insert 5 roles and 5 users, parse/chunk/flag/store/embed/index 12 document versions (63 chunks): **1.31 s, 1.29 s, 1.36 s** over three runs.

## 4. Test suites

| Suite | Result |
|---|---|
| `python -m pytest` (embedded Qdrant) | 81 passed |
| `TEST_QDRANT_URL=http://127.0.0.1:8333 python -m pytest --cov=backend/app` | 81 passed, 95% line coverage (1523 statements, 82 missed) |
| Playwright `copilot.spec.ts` (Chromium) | 8 passed |
| `npm run lint && npm run build` | clean |

GitHub Actions results are linked from the README badge/Actions tab once the workflow has run; they are not copied here unless observed.

## Limitations of these measurements

- 40 synthetic questions written alongside a synthetic 12-document corpus; a few questions were also used as manual probes while building the answer engine. Results are optimistic relative to real enterprise documents and real user phrasing.
- No LLM was evaluated. Groundedness of 100% is a property of the extractive engine (it only emits verbatim sentences), not evidence that an LLM would be grounded.
- Latency is single-user, localhost, warm caches.
- The usage dashboard shows whatever was stored by the demo runs; it contains no real users.
