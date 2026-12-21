# Enterprise RAG Copilot

Permission-aware question answering over company documents. Every answer quotes its sources verbatim, citations are verified before they are shown, and the copilot **abstains** when the documents the user may read do not support an answer.

> **Demo mode, synthetic data.** The default configuration runs without any paid API key: answers come from a deterministic *extractive* engine (it selects and quotes evidence sentences; it does not generate text), and embeddings come from a local feature-hashing embedder (lexical/sub-word similarity, **not** a neural model). All documents, people and numbers belong to a fictional company, *Lakeshore Analytics Inc.* An OpenAI-compatible LLM and embeddings API can be switched on, but that path has only been tested against mocked HTTP responses, not a live provider.

![Cited answer with source viewer](screenshots/02-cited-answer-source-viewer.png)

## Summary

Enterprise RAG Copilot is a retrieval-augmented generation (RAG) chatbot for internal company documents. It combines permission-aware hybrid retrieval (PostgreSQL full-text search + Qdrant vector search), verbatim citations that are verified before display, and explicit abstention when the evidence is too weak. Quality is measured on a labelled 40-question evaluation set (Recall@6, citation correctness, groundedness, abstention accuracy, cross-role leaks, latency), and the latest evaluation run can be exported as a JSON benchmark report or a per-question CSV from the API or the Evaluation page.

| Measured on the 40-question synthetic set (extractive engine, see [BENCHMARKS.md](BENCHMARKS.md)) | Result |
|---|---|
| Recall@6 | 100.0% (28/28 answerable questions) |
| Citation correctness (verified, expected and current document) | 100.0% (25/25 answered) |
| Abstention accuracy | 92.5% (37/40), 0 false answers on 12 unanswerable questions |
| Cross-role leaks | 0 |
| Backend tests / end-to-end tests | 90 pytest passed (95% coverage) / 8 Playwright passed |

## Problem

Employees ask the same policy questions again and again, and the answers are spread across handbooks, policies and runbooks that change over time and are not all meant for everyone. A naive chatbot over those documents causes three problems:

1. **Leaks**: it retrieves a confidential HR or finance passage and paraphrases it to someone who should not see it.
2. **Stale answers**: it mixes the 2025 and 2026 versions of a policy.
3. **Confident fabrication**: it answers questions that the documents do not cover.

## Solution

| Concern | What this project does |
|---|---|
| Access control | ACL (role → document version) is enforced **before ranking** in both retrieval legs (SQL join + Qdrant payload filter), then re-checked in PostgreSQL. Restricted documents return 404 rather than 403. |
| Versioning | Uploading into an existing *document family* creates version N+1 and marks the old version superseded. Only current versions are retrievable; answers say which version they used. |
| Grounding | Answers are made of verbatim evidence sentences with `[n]` markers. Each quote is located inside its chunk before it is stored; unverifiable citations are dropped. |
| Abstention | If the selected evidence covers less than 50% (IDF-weighted) of the question's informative terms, the copilot abstains and gives the reason. |
| Untrusted content | Instruction-like text in documents is flagged at ingestion; flagged paragraphs are never used as answer text, and the optional LLM path wraps evidence in data delimiters and verifies quotes. |
| Feedback & usage | 👍/👎 with reasons (one per user and answer), and an admin dashboard computed from stored rows. |
| Measurement | A 40-question synthetic evaluation set runs through the live pipeline from the UI, the API or the CLI. |

## Features

- **Document upload and parsing**: Markdown, text, HTML (scripts/comments stripped) and PDF (`pypdf`), up to 5 MB, UTF-8 checks, normalisation (zero-width and control characters removed).
- **Chunking**: section-aware, paragraph-packing chunker with character offsets back into the parsed text (≤ 900 chars, 120-char overlap inside a section).
- **Hybrid retrieval**: PostgreSQL full-text search (`ts_rank_cd`, GIN index) + Qdrant cosine search, fused with reciprocal rank fusion (k = 60), top-6.
- **Cited answers** with a source viewer that highlights the exact quote in the stored chunk.
- **Abstention** with machine-readable reasons (`no_accessible_evidence`, `insufficient_evidence_coverage`, …).
- **Role-based access before retrieval**: 5 roles (employee, hr, finance, engineering, admin); the admin role manages documents but still only reads what ACLs grant.
- **Document versioning** with version history, superseded markers and per-answer version notes.
- **Feedback** (idempotent per user/message) and **conversation history**.
- **Admin usage dashboard** (Recharts): questions, abstention rate, latency, satisfaction, verified-citation rate, flagged chunks and questions, per-day and per-role charts, top cited documents.
- **Evaluation page / API / CLI** computing Recall@k, citation correctness, groundedness, abstention accuracy, expected-fact hit rate, cross-role leaks and latency.
- **Evaluation & benchmark export**: `GET /api/admin/evaluations/report` returns a JSON benchmark report of the latest stored run (headline metrics with definitions, latency breakdown overall / answered / abstained, per-category results and latency, and a list of failures such as false abstentions, false answers, incorrect citations and leaks); `GET /api/admin/evaluations/report.csv` downloads one row per question. Both are admin-only, and the Evaluation page has matching export buttons.
- **Failure handling**: if Qdrant is unreachable, retrieval falls back to lexical-only and says so; if the LLM fails after bounded retries, the extractive engine answers and says so; documents are stored even when indexing fails (`index_status: pending`, fix with `scripts/reindex.py`).
- **Security**: demo users only from loopback, bearer-token auth in production (SHA-256 hashes stored), rate limiting, body-size limit, security headers, idempotency keys for chat, structured JSON logs without question text.

## Screenshots (captured from the running app)

| | |
|---|---|
| ![Ask](screenshots/01-ask-empty.png) Ask page with role-specific suggestions | ![Answer](screenshots/02-cited-answer-source-viewer.png) Cited answer, version note, source viewer |
| ![Abstain](screenshots/03-abstention-cross-role.png) Employee asks an HR-only question → abstains | ![HR](screenshots/04-hr-allowed-answer.png) HR asks the same question → answered |
| ![Docs](screenshots/05-documents-acl-versions-flags.png) Documents, ACL editor, chunks, injection flags | ![Dashboard](screenshots/06-usage-dashboard.png) Usage dashboard |
| ![Eval](screenshots/07-evaluation.png) Evaluation run (40 questions) | ![Export](screenshots/10-evaluation-export.png) Evaluation page with benchmark report (JSON) and CSV export |
| ![Mobile](screenshots/09-mobile.png) Mobile layout | |

## Architecture

```mermaid
flowchart LR
  U[Browser: React UI] -->|X-Demo-User / Bearer| API[FastAPI]
  subgraph Ingestion
    API --> P[Parse md/txt/html/pdf] --> C[Chunk + flag injection] --> PG[(PostgreSQL: documents, chunks, ACL, versions)]
    C --> E[Embed: hashing or API] --> Q[(Qdrant: vectors + role_ids + is_current)]
  end
  subgraph Question answering
    API --> L[Lexical search: SQL join on ACL] --> F[RRF fusion]
    API --> V[Vector search: Qdrant filter on role_ids] --> F
    F --> R[ACL + version re-check in PostgreSQL] --> G[Extractive answer or optional LLM]
    G --> CV[Citation verification] --> A{Covered and verified?}
    A -->|yes| ANS[Cited answer + version notes]
    A -->|no| ABS[Abstain with reason]
  end
  ANS --> PG
  ABS --> PG
```

More detail, trust boundaries and failure paths: [ARCHITECTURE.md](ARCHITECTURE.md).

## Tech stack (pinned)

Backend: Python 3.12/3.13, FastAPI 0.115.6, SQLAlchemy 2.0.36, Alembic 1.14.0, psycopg 3.2.3, Pydantic 2.10.4, qdrant-client 1.13.3, pypdf 5.1.0, httpx 0.28.1.
Data: PostgreSQL 17, Qdrant 1.13.6 (server, or qdrant-client's embedded local mode).
Frontend: React 19, TypeScript 5.8, Vite 6, Tailwind CSS 4, Recharts 2.15, React Router 7.
Tests: pytest 8.3.4 (+ pytest-cov), Playwright 1.65.1. CI: GitHub Actions. Exact frontend versions are in `frontend/package-lock.json`.

Stack changes versus the brief: none removed. "Local embeddings" is implemented as a dependency-free hashing embedder instead of a downloaded neural model so that demo mode and CI are reproducible offline; this is a quality trade-off (see Limitations).

## Setup

### Option A: Docker Compose

```bash
cp .env.example .env            # set POSTGRES_PASSWORD
docker compose up --build       # http://127.0.0.1:8080
```

The backend container runs migrations and the idempotent seed on start. All published ports are bound to `127.0.0.1`. **Note:** Docker was not available on the machine this project was built on, so the compose file and Dockerfiles have not been run; the stack below (Option B) is what was run and tested.

### Option B: local processes (tested)

Prerequisites: Python 3.12+, Node 22+, PostgreSQL 15+ and either a Qdrant server or nothing (embedded Qdrant).

**Linux / macOS**

```bash
# 1. database
createuser rag -P            # password e.g. change-me-local-only
createdb rag -O rag
# 2. Qdrant (optional; omit QDRANT_URL to use the embedded in-memory store)
#    e.g. download a release binary from github.com/qdrant/qdrant/releases and run ./qdrant
# 3. backend
cd backend
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
cp ../.env.example .env      # edit DATABASE_URL / QDRANT_URL
python -m scripts.seed --reset
uvicorn app.main:app --host 127.0.0.1 --port 8310
# 4. frontend (new terminal)
cd frontend && npm ci && npm run dev -- --port 5410 --host 127.0.0.1   # http://127.0.0.1:5410
```

**Windows (PowerShell)**

```powershell
cd backend
py -3.12 -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item ..\.env.example .env   # edit DATABASE_URL / QDRANT_URL
python -m scripts.seed --reset
uvicorn app.main:app --host 127.0.0.1 --port 8310
# new terminal
cd frontend; npm ci; npm run dev -- --port 5410 --host 127.0.0.1
```

With an embedded Qdrant (`QDRANT_URL` empty, `QDRANT_PATH=:memory:`) the vector index lives inside the API process; at startup the API rebuilds it from PostgreSQL when it is empty, so seeding from a separate process still works.

### Useful commands

| Command (from `backend/`) | Purpose |
|---|---|
| `python -m scripts.seed [--reset]` | Migrate and load the synthetic corpus (idempotent without `--reset`) |
| `python -m scripts.reindex` | Rebuild Qdrant from PostgreSQL |
| `python -m scripts.evaluate [--lexical-only] [--out f.json]` | Run the 40-question evaluation |
| `python -m scripts.create_token <email>` | Issue a production bearer token (printed once) |
| `alembic upgrade head` | Apply migrations manually (`AUTO_MIGRATE=false`) |

## Demo

Five-minute script: [docs/DEMO.md](docs/DEMO.md). Short version: ask as *Alex (Employee)* "How many vacation days…?" (answer from the 2026 handbook, v1 excluded), open the source; ask "What is the salary band for a Senior Data Engineer?" (abstains), switch to *Priya (HR)* and ask again (answered); as *Kim (KB Admin)* upload a new Travel Policy version and watch answers change; open the dashboard and run the evaluation.

## API

OpenAPI: `http://127.0.0.1:8310/docs` (Swagger) and `/openapi.json`.

| Method & path | Auth | Purpose |
|---|---|---|
| `GET /api/health`, `GET /api/config` | none | Liveness; non-secret runtime labels (engine, embeddings, vector store) |
| `GET /api/demo-users` | demo only | Seeded users for the user switcher |
| `GET /api/me` | user | Current user and role |
| `POST /api/documents` (multipart) | admin | Upload: `file`, `title`, `roles`, optional `family_key`, `classification`, `effective_date` |
| `GET /api/documents[?include_superseded=true]` | user | Documents the caller's role can read (admin: all) |
| `GET /api/documents/{id}` · `/versions` · `/chunks` | user with ACL | Metadata, version history, chunks |
| `PUT /api/documents/{id}/acl` | admin | Replace the roles allowed to read a version |
| `POST /api/chat` | user | `{message, conversation_id?}` → answer or abstention, citations, version notes. Optional `Idempotency-Key` header |
| `GET /api/conversations`, `GET /api/conversations/{id}` | owner | History |
| `GET /api/citations/{id}` | owner with ACL | Citation with full chunk and quote offsets |
| `POST /api/feedback` | owner | `{message_id, rating: 1/-1, reason?, comment?}`; one rating per user and answer (upsert) |
| `GET /api/admin/usage` | admin | Dashboard metrics from stored rows |
| `POST /api/admin/evaluations`, `GET /api/admin/evaluations/latest` | admin | Run / read the evaluation |
| `GET /api/admin/evaluations/report` | admin | JSON benchmark report of the latest stored run (metrics, latency breakdown, per-category results, failures) |
| `GET /api/admin/evaluations/report.csv` | admin | Per-question results of the latest stored run as a CSV download |
| `POST /api/admin/reindex` | admin | Rebuild the vector index |

Errors are JSON `{"detail": …}` (validation errors add `errors[]`); 401 unauthenticated, 403 wrong role, 404 not found *or not permitted*, 409 evaluation users missing, 413 too large, 422 invalid input, 429 rate limited, 503 database or vector store unavailable.

## Data provenance

Everything in `sample-data/` was written for this project: 12 document versions (10 current) for the fictional Lakeshore Analytics Inc., including two conflicting version pairs (handbook 2025→2026, expense policy v1→v2), three role-restricted documents and two documents with simulated prompt-injection attacks (`vendor-onboarding-faq.md`, hidden `<div>` in `office-guide.html`). `sample-data/eval/questions.json` holds 40 hand-labelled questions. No real company, employee or customer data is used.

## Tests

| Suite | Command | Result (2026-11-27, this machine) |
|---|---|---|
| Backend unit + API integration + security + migration (embedded Qdrant) | `python -m pytest` | 81 passed |
| Same suite after the evaluation export feature (2026-12-20) | `python -m pytest --cov=backend/app` | 90 passed, 95% line coverage |
| Same suite against a Qdrant 1.13.6 server | `TEST_QDRANT_URL=http://127.0.0.1:8333 python -m pytest --cov=backend/app` | 81 passed, 95% line coverage |
| End-to-end (Playwright, Chromium) | `cd tests/e2e && npm ci && npx playwright test copilot.spec.ts` | 8 passed |
| Frontend lint + type-check + build | `cd frontend && npm run lint && npm run build` | clean |

CI (`.github/workflows/ci.yml`) runs the backend suite against Postgres 17 and Qdrant service containers, the frontend build, the Playwright suite and a gitleaks scan of the full history. Measured quality and latency numbers: [BENCHMARKS.md](BENCHMARKS.md).

## Security

See [SECURITY.md](SECURITY.md). In short: synthetic data only; secrets only via environment; demo mode is unauthenticated **and** loopback-only; production needs bearer tokens; ACLs enforced before retrieval and re-checked; restricted resources return 404; retrieved text is untrusted; no external writes or messages exist in this application.

## Known limitations

- **Hashing embeddings are not semantic.** Paraphrases with no shared words ("minimum password length" vs "at least 14 characters") are missed; 3 of 28 answerable evaluation questions abstained for this reason. On this small corpus, disabling the vector leg changed none of the evaluation metrics, so the hybrid design is demonstrated but its benefit is **not** shown with these embeddings.
- **Extractive answers** quote sentences; they do not synthesise across documents, resolve pronouns or do arithmetic. Groundedness is 100% by construction for this engine and therefore says little about LLM behaviour.
- **The LLM path is tested only with mocked HTTP responses.** No real model was called.
- **Injection detection is pattern-based** and will miss novel phrasings; the main protection is that the extractive engine never follows instructions and the LLM path verifies quotes.
- **Small synthetic evaluation set** (40 questions, written by the same author/tooling as the corpus). Results do not predict performance on real company documents.
- Single-process in-memory rate limiter; no SSO/OIDC (bearer tokens only); no document deletion endpoint; OCR for scanned PDFs is not supported.
- Docker Compose has not been executed (no Docker on the build machine).
- No n8n workflow is included: there is no external automation in this project, so `workflows/` is intentionally absent.

## Roadmap

1. Optional neural embeddings (e.g. a small local sentence-transformer) and a measured comparison on the same question set.
2. Live LLM evaluation with a real provider, recording groundedness and citation correctness separately from the extractive engine.
3. OIDC/SSO with group-to-role mapping; per-document owners and review workflow for new versions.
4. Document deletion/retention policies and an audit log export.
5. Larger, independently written evaluation set.

## Portfolio notes

Repository description, topics and resume bullets: [docs/PORTFOLIO.md](docs/PORTFOLIO.md). Interview guide: [docs/INTERVIEW.md](docs/INTERVIEW.md). Case study (fictional scenario): [CASE_STUDY.md](CASE_STUDY.md).

## License

MIT — see [LICENSE](LICENSE).
