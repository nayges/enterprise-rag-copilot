# Architecture

## Components

```mermaid
flowchart TB
  subgraph Client["Browser (untrusted)"]
    UI[React + TypeScript UI]
  end
  subgraph API["FastAPI process (trusted)"]
    MW[Middleware: rate limit, body size, security headers, CORS]
    AUTH[Auth: demo user from loopback / bearer token]
    ING[Ingestion service]
    RET[Hybrid retrieval]
    ANS[Answer engine: extractive or LLM adapter]
    VER[Citation verifier]
    EVAL[Evaluation runner]
  end
  PG[(PostgreSQL 17: system of record)]
  QD[(Qdrant: derived vector index)]
  LLM[(Optional OpenAI-compatible API: untrusted output)]
  UI --> MW --> AUTH
  AUTH --> ING --> PG
  ING --> QD
  AUTH --> RET --> PG
  RET --> QD
  RET --> ANS --> VER --> PG
  ANS -. optional .-> LLM
  EVAL --> RET
```

## Data model

```mermaid
erDiagram
  ROLE ||--o{ USER : has
  ROLE ||--o{ ACL : granted
  DOCUMENT ||--o{ ACL : "readable via"
  DOCUMENT ||--o{ CHUNK : contains
  DOCUMENT ||--o| DOCUMENT : "superseded_by"
  USER ||--o{ CONVERSATION : owns
  CONVERSATION ||--o{ MESSAGE : contains
  MESSAGE ||--o{ CITATION : cites
  CITATION }o--|| CHUNK : quotes
  MESSAGE ||--o{ FEEDBACK : rated
  USER ||--o{ FEEDBACK : gives
```

Constraints (all in `backend/alembic/versions/0001_initial_schema.py`): unique `(family_key, version)`, unique `(family_key, content_hash)` (idempotent re-upload), a partial unique index allowing only one current version per family, unique `(document_id, role_id, permission)` on ACL, unique `(message_id, user_id)` on feedback, check constraints on classification, rating, sender, version ≥ 1 and chunk spans. Every table has an integer id and a `created_at` timestamp (feedback also `updated_at`). Extra tables: `messages` (both sides of a conversation), `idempotency_records`, `evaluation_runs`.

## Request flow: question answering

1. **Authenticate.** Demo: `X-Demo-User` email, accepted only from a loopback client (`DEMO_ALLOW_REMOTE=false`). Production: `Authorization: Bearer`, matched by SHA-256 hash.
2. **Lexical leg.** PostgreSQL `to_tsquery('english', t1 | t2 | …)` over `chunks`, joined to current documents with an `EXISTS` ACL check for the user's role. Top 20 by `ts_rank_cd`.
3. **Vector leg.** Query embedded with the configured embedder; Qdrant `query_points` with a filter `role_ids ∈ user roles AND is_current = true`. Top 20.
4. **Fusion.** Reciprocal rank fusion, `score = Σ 1/(60 + rank)`.
5. **Re-check.** Candidate ids are re-loaded from PostgreSQL with the same ACL and current-version predicates; anything that fails (e.g. a stale vector payload) is dropped and counted in `notes`.
6. **Answer.**
   * *Extractive (default)*: informative query terms are weighted by IDF over the chunks the user can read (terms absent from that corpus get extra weight). Sentences inside paragraphs that contain injection patterns are skipped. The best-covering sentence is chosen, then up to two more sentences that add coverage and are on-topic (same document, or match ≥ 2 query terms), stopping at 85% coverage. If weighted coverage < `MIN_QUERY_COVERAGE` (0.5) → abstain.
   * *LLM (optional)*: chunks are wrapped in `<evidence chunk_id=…>` delimiters with a system instruction that evidence is data. Output must validate against a Pydantic schema `{abstain, answer, citations[{chunk_id, quote}]}`; up to `LLM_MAX_RETRIES` retries with back-off and a timeout.
7. **Verify citations.** Each quote must be found (whitespace-insensitive) inside the cited chunk, which must be one of the retrieved chunks. Unverified LLM citations are removed; an LLM answer with no verified citation becomes an abstention.
8. **Persist and respond.** User and assistant messages, citations (quote + offsets + verified flag), latency, retrieval mode. Version notes list superseded versions of cited families.

## Ingestion flow

Parse → normalise → SHA-256 → (same family + same hash ⇒ return existing, idempotent) → demote the current version → chunk (section-aware, offsets kept) → flag instruction-like chunks → insert document, chunks and ACL in one transaction → embed and upsert to Qdrant with `role_ids`/`is_current` payloads → set `is_current=false` on the previous version's points. If Qdrant fails, the document is still committed and `index_status` is `pending`; `scripts/reindex.py`, `POST /api/admin/reindex` or the next API start (when the collection is empty) rebuilds the index.

## Trust boundaries

| Boundary | Treatment |
|---|---|
| Browser → API | All input validated by Pydantic/FastAPI (length limits, enums, regex for family key and dates); upload size capped; rate limited; demo identity trusted only from loopback. |
| Document content → system | Untrusted. Parsed as text only (HTML tags and scripts stripped, never rendered as HTML; React escapes output). Injection-like text is flagged and quarantined from answers. |
| Retrieved text → LLM | Untrusted data inside delimiters; the model's output is untrusted too and must pass schema validation and quote verification. |
| Qdrant → API | Treated as a cache. ACL and version are always re-checked against PostgreSQL. |
| API → logs | Questions are logged only as a 12-character hash and length; no document text, tokens or headers. |

## Failure paths

| Failure | Behaviour | Test |
|---|---|---|
| Qdrant down or slow | Lexical-only retrieval, note shown to user, `retrieval_mode = lexical-only` | `test_vector_store_outage_falls_back_to_lexical` |
| Stale vector payload grants extra roles | Dropped by PostgreSQL re-check | `test_stale_vector_payload_is_caught_by_postgres_recheck` |
| Empty vector index at startup | Rebuilt from PostgreSQL | `test_startup_rebuilds_empty_vector_index` |
| LLM HTTP error / malformed JSON / schema violation | Bounded retries, then extractive fallback with a note | `test_llm_bounded_retries_then_error`, `test_llm_retry_recovers_after_malformed_output` |
| LLM cites text that is not in the evidence | Citation dropped; abstain if none remain | `test_llm_fabricated_or_out_of_set_citations_are_dropped_and_answer_abstains` |
| Unsupported / corrupt / empty upload | 422 with a reason; nothing stored | `test_parse_errors`, `test_upload_permissions_and_validation` |
| Database error | 503 `{"detail": "Database error"}`, details only in logs | handler in `main.py` |
| Duplicate request | `Idempotency-Key` replay for chat; content-hash dedupe for uploads; feedback upsert | `test_chat_idempotency_key_replays_response`, `test_upload_new_version_changes_answers`, `test_feedback_is_idempotent_per_user` |

## Configuration knobs

`RETRIEVAL_TOP_K` (6), `RETRIEVAL_CANDIDATES` (20), `RRF_K` (60), `MIN_QUERY_COVERAGE` (0.5), `MAX_ANSWER_SENTENCES` (3), `EMBEDDINGS_DIM` (512), chunk size 900 / overlap 120 characters (code constant).
