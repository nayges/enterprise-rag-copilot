# Security

## Reporting

This is a portfolio project. Please report issues through a GitHub issue without including exploit details, or privately to the repository owner.

## Controls implemented

| Area | Control | Where |
|---|---|---|
| Authentication | Demo: `X-Demo-User` for seeded users, **only from loopback clients**; server binds to 127.0.0.1 by default. Production: bearer tokens, only SHA-256 hashes stored, issued with `scripts/create_token.py`. | `app/security.py` |
| Authorization | Role-based ACL per document version, enforced in SQL and in the Qdrant filter **before** ranking, re-checked in PostgreSQL afterwards. Admin role manages documents but reads only what ACLs grant. Restricted documents, chunks, citations and other users' conversations return 404. | `services/retrieval.py`, `routers/*` |
| Input validation | Pydantic schemas with length limits and enums; regex for family keys and dates; upload type, UTF-8 and 5 MB checks; 6 MB request body limit. | `schemas.py`, `routers/documents.py`, `security.py` |
| Untrusted content | HTML scripts/styles/comments stripped; zero-width and control characters removed; injection-pattern flagging; flagged paragraphs never used as answer text; output rendered as text by React. | `services/parsing.py`, `services/guard.py`, `services/answer.py` |
| LLM output | JSON schema validation, verbatim quote verification, abstention when unverifiable, timeouts and bounded retries. Disabled by default. | `services/answer.py` |
| Abuse | Per-IP sliding-window rate limit (120/min default). | `security.py` |
| Headers | `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, CSP on API responses and in nginx, `Cache-Control: no-store`. | `security.py`, `frontend/nginx.conf` |
| Idempotency | `Idempotency-Key` for chat; content hash for uploads; one feedback row per user/answer. | `routers/chat.py`, `services/ingest.py` |
| Logging | JSON logs with question hash + length only; no document text, tokens or headers; generic error messages to clients. | `logging_setup.py`, `main.py` |
| Secrets | Only via environment / git-ignored `.env`; `.env.example` contains placeholders; gitleaks scan in CI over full history. | `.gitignore`, `.gitleaks.toml`, CI |
| External actions | None. The application sends no email or messages and calls no external API unless an LLM/embeddings key is configured. | — |
| Containers | Non-root user in the backend image; compose publishes ports on 127.0.0.1 only; database and Qdrant not published. | `backend/Dockerfile`, `docker-compose.yml` |

## Known gaps

- Pattern-based injection detection can be bypassed by new phrasings; it is a second line of defence.
- In-memory rate limiter is per process; use a gateway or Redis-backed limiter for multiple replicas.
- No SSO/OIDC, MFA, token expiry or rotation UI; tokens are revoked by clearing `api_token_hash`.
- No malware scanning of uploads; PDFs are parsed by `pypdf` in-process.
- Qdrant has no API key in the local/compose setup; keep it on a private network.
- Not penetration-tested. Do not use with real confidential data without a review.
