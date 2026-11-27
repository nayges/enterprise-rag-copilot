# Case study: policy Q&A at Lakeshore Analytics (fictional)

> **Everything in this case study is fictional.** Lakeshore Analytics Inc., its staff, policies and volumes are invented to illustrate how the system would be evaluated. No real organisation used this software and no real outcomes were measured.

## Situation

Lakeshore Analytics (fictional, ~400 employees) keeps its handbook, expense, travel, security and parental-leave policies in a shared drive, plus team-only documents: HR compensation bands, the finance quarter-close procedure and the engineering on-call runbook. Policies were revised in 2026 (more vacation days, a new meal allowance), and both versions still circulate. The People team answers many repetitive policy questions by hand.

## Goals and constraints

- Answer routine policy questions with a link to the exact passage.
- Never show HR, finance or engineering-only content to other roles.
- Prefer "I don't know" over a wrong answer.
- Use the current version of a policy and say so.
- Run a pilot without sending documents to an external AI provider.

## Solution design

- PostgreSQL holds documents, versions, chunks, ACLs, conversations, citations and feedback; Qdrant holds a rebuildable vector index whose points carry `role_ids` and `is_current`.
- ACLs filter both retrieval legs before ranking; PostgreSQL re-checks every candidate.
- The pilot uses the deterministic extractive engine: it can only quote existing sentences, so it cannot invent policy. An LLM can be enabled later behind the same citation verifier.
- Documents containing instruction-like text are flagged; the vendor FAQ and office guide in the sample set contain simulated attacks.

## Implementation approach

1. Vertical slice: upload → chunk → lexical search → extractive answer with citations.
2. ACL and versioning in the data model and both retrieval legs; cross-role tests.
3. Qdrant vector leg and RRF fusion; failure fallback to lexical-only.
4. Citation verification, abstention reasons, feedback, usage dashboard.
5. Evaluation set and runner, UI, CI.

## Validation methodology

- 40 labelled questions (28 answerable, 12 that must abstain) run through the live pipeline; metrics defined in [BENCHMARKS.md](BENCHMARKS.md).
- Cross-role tests: the same question asked by every role; only the permitted role may receive an answer or a citation.
- Malicious documents: assert that injected text never appears in answers.
- Version conflicts: assert answers contain the 2026 value and never the superseded one.

Measured on the synthetic set: Recall@6 100%, abstention accuracy 92.5% (3 false abstentions, 0 false answers), citation correctness 100%, 0 cross-role leaks, server p50 latency ≈ 10 ms.

## Expected benefits (estimate, not a measured outcome)

The arithmetic below is deterministic, but **every input is a fictional assumption**. The result is *capacity* (staff hours that could be redirected), **not cash savings**: no salary cost disappears unless the organisation changes staffing or avoids hiring, which this project does not measure.

| Input (assumed) | Value |
|---|---|
| Policy questions reaching HR per month | 300 |
| Minutes of HR time per question (find, check version, reply) | 6 |
| Share the copilot answers with a verified citation | 89% (25/28 answerable questions answered in the synthetic evaluation; real rate unknown) |
| Share of answered questions that still need HR follow-up | 20% |
| Loaded HR cost per hour | $55 |

```
deflected questions / month = 300 × 0.89 × (1 − 0.20)      = 213.6
capacity released / month   = 213.6 × 6 min / 60            = 21.4 hours
estimated capacity value    = 21.4 h × $55                  = $1,175 per month (≈ $14,100 per year)
```

Realised cash savings: **$0 unless** headcount, overtime or contractor spend actually changes. A real pilot should measure deflection from ticket data rather than assume it.

## Risks

| Risk | Mitigation in this project | Residual |
|---|---|---|
| Leaking restricted content | ACL before retrieval, re-check, 404s, tests | Misconfigured ACLs by an admin |
| Wrong or stale answer | Current-version filter, verbatim quotes, version notes, abstention | Wrong content in the source document itself |
| Prompt injection via documents | Flagging and quarantine; extractive engine does not follow instructions | Novel phrasings when an LLM is enabled |
| Low recall for paraphrased questions | Abstains instead of guessing; feedback captures misses | Users may find abstentions frustrating; needs semantic embeddings |
| Over-reliance | Sources shown for every answer; "contact the policy owner" on abstention | Human judgement still needed for edge cases |

## Next steps for a real pilot

Real (approved) documents, SSO group mapping, a semantic embedding model, an independently written question set from real tickets, and measurement of deflection and satisfaction over 4–6 weeks.
