# Contributing

This is a portfolio project, but issues and pull requests are welcome.

## Before opening a pull request

```bash
python -m pytest --cov=backend/app                 # backend tests (embedded Qdrant by default)
(cd frontend && npm run lint && npm run build)      # no lint/type errors
(cd tests/e2e && npx playwright test copilot.spec.ts)
```

## Guidelines

- ACL changes must come with a cross-role test (`tests/backend/test_api.py::test_cross_role_access` is the model).
- Never let unverified text reach an answer: new answer engines must go through `verify_quote`.
- Never commit secrets or real company data; sample data must be clearly fictional.
- Benchmarks must be measured and include the environment; re-run `scripts/evaluate.py` after retrieval or answer changes.
- Schema changes need an Alembic migration.
