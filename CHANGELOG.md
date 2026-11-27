# Changelog

## 1.0.0 — 2026-11-27

- Ingestion of Markdown, text, HTML and PDF with section-aware chunking and injection flagging.
- PostgreSQL schema with Alembic migration: users, roles, documents (versions), chunks, ACL, conversations, messages, citations, feedback, idempotency records, evaluation runs.
- ACL-aware hybrid retrieval (PostgreSQL FTS + Qdrant, RRF) with PostgreSQL re-check and lexical fallback.
- Deterministic extractive answer engine with abstention; optional OpenAI-compatible LLM adapter with schema validation and quote verification.
- REST API with OpenAPI docs; demo (loopback-only) and production (bearer token) modes.
- React UI: chat with source viewer and feedback, documents/versions/ACL management, usage dashboard, evaluation runner.
- 40-question synthetic evaluation set, CLI evaluator, HTTP latency benchmark.
- pytest suite, Playwright E2E tests, GitHub Actions CI with gitleaks.
