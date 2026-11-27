# Portfolio material

## Repository description

Permission-aware enterprise RAG copilot: ACL-filtered hybrid retrieval (PostgreSQL FTS + Qdrant), verified citations, abstention, document versioning, feedback and an admin dashboard. FastAPI + React. Runs offline in a labelled demo mode.

## Topics

`rag` `retrieval-augmented-generation` `fastapi` `react` `typescript` `postgresql` `qdrant` `hybrid-search` `access-control` `citations` `enterprise-search` `prompt-injection` `tailwindcss` `playwright`

## Portfolio / LinkedIn description

Built an enterprise knowledge copilot that answers employee policy questions only from documents the user's role may read. Access control is enforced inside both retrieval legs (PostgreSQL full-text and Qdrant vector search) before ranking, every answer quotes verified sources, superseded policy versions are excluded, and the copilot abstains when evidence is missing. A 40-question synthetic evaluation set measured 100% Recall@6, 92.5% abstention accuracy with zero false answers, and zero cross-role leaks. Includes document versioning, prompt-injection quarantine, feedback, an admin usage dashboard, Playwright tests and CI. Demo data is fictional; the default engine is deterministic and uses no paid AI API.

## Resume bullets (truthful to what is implemented)

- Built a permission-aware RAG service (FastAPI, PostgreSQL, Qdrant) that applies role-based ACLs inside both lexical and vector retrieval before ranking and re-verifies candidates, with 0 cross-role leaks across a 40-question test set.
- Implemented grounded answering with verbatim citation verification, abstention reasons and document versioning; measured 100% Recall@6 and 92.5% abstention accuracy (0 false answers) on a synthetic policy corpus.
- Delivered a React/TypeScript UI with source viewer, document/ACL management, usage dashboard and an in-app evaluation runner, covered by 81 pytest and 8 Playwright tests in GitHub Actions CI.

## AI-assisted development

This repository was produced with an AI coding assistant working from a written brief, under the repository owner's direction. The assistant wrote most of the code, tests and documentation; it also ran the tests, the evaluation and the screenshot capture on a development machine and recorded the actual outputs. The owner is responsible for reviewing the code, understanding the design decisions (see [INTERVIEW.md](INTERVIEW.md)) and running the demo before presenting it. Benchmarks and test counts in this repository come from real runs; no results were invented.
