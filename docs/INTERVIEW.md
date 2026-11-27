# Interview guide

This project was built with substantial help from an AI coding assistant (see [PORTFOLIO.md](PORTFOLIO.md)). The answers below explain the design decisions and trade-offs so they can be discussed honestly; they do not claim that every line was hand-written.

**Q: Why enforce access control before retrieval instead of filtering the final answer?**
Filtering afterwards means restricted text has already influenced ranking or, with an LLM, the generated answer. Here the role filter is part of the SQL query and the Qdrant query, so restricted chunks never become candidates. A PostgreSQL re-check after fusion covers stale vector payloads (tested by deliberately corrupting a payload).

**Q: Why return 404 instead of 403 for restricted documents and citations?**
A 403 confirms the resource exists. 404 avoids revealing the existence of, for example, a compensation-bands document to someone outside HR.

**Q: Why an extractive engine instead of an LLM by default?**
It runs offline, is deterministic for tests and CI, and cannot fabricate policy text because it only quotes sentences. The cost is poorer phrasing and no synthesis across documents. The LLM adapter exists behind the same verifier, but it has only been tested with mocked responses.

**Q: How does abstention work?**
Informative question terms are weighted by IDF over the chunks the user can read; words that don't appear in that corpus get extra weight. If the chosen evidence sentences cover less than half of the weighted terms, the system abstains. It's a heuristic: it caused 3 false abstentions on paraphrases and 0 false answers on the evaluation set. I chose the threshold to favour abstaining, because a wrong policy answer costs more than "please check with HR".

**Q: What does hybrid retrieval add here?**
In principle the vector leg catches wording differences. With the dependency-free hashing embeddings, the ablation showed no change on this corpus — I report that rather than claim a benefit. A neural embedding model is the obvious next experiment.

**Q: How are document versions handled?**
Versions share a `family_key`; a partial unique index guarantees one current version per family. Uploading new content into a family supersedes the old version in PostgreSQL and flips `is_current` on its Qdrant points. Re-uploading identical content is idempotent via a content hash.

**Q: How do you defend against prompt injection in documents?**
Layered: documents are parsed as text, injection-like paragraphs are flagged and never used as answer text, the LLM path wraps evidence in data delimiters and must return quotes that exist verbatim in retrieved chunks, and LLM output is schema-validated. Pattern matching alone is weak, so the key property is that answers are built from verified quotes.

**Q: What happens if Qdrant is down?**
Retrieval falls back to PostgreSQL full-text search and the response says so. Uploads are still stored with `index_status: pending`; the index can be rebuilt from PostgreSQL, and the API rebuilds an empty index at startup.

**Q: How did you measure quality, and what are the limits?**
A 40-question labelled set with answerable, cross-role and out-of-corpus questions, run through the live pipeline. Metrics: Recall@k, citation correctness, groundedness, abstention accuracy, fact hit rate, leaks, latency. Limits: small, synthetic, written alongside the corpus; groundedness is trivially 100% for an extractive engine.

**Q: What would you change for production?**
SSO with group-to-role mapping, a semantic embedding model, an evaluated LLM, a shared rate limiter, token expiry, upload malware scanning, audit-log export and an evaluation set built from real tickets.

**Q: Trade-off you're least happy with?**
The coverage heuristic. It's transparent and testable, but it is lexical. A cross-encoder re-ranker or an LLM judgement (with verification) would likely reduce false abstentions.
