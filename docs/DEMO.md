# Five-minute demo script

Setup (before the call): Qdrant and PostgreSQL running, `python -m scripts.seed --reset`, API on 127.0.0.1:8310, UI on 127.0.0.1:5410.

| Time | Do | Say |
|---|---|---|
| 0:00 | Open the Ask page as **Alex Rivera (Employee)**. Point at the yellow banner. | "This is a permission-aware policy copilot. It's running in demo mode: synthetic documents for a fictional company, a deterministic extractive answer engine and local hashing embeddings, so no AI API key is involved." |
| 0:30 | Click *How many vacation days do full-time employees get per year?* | "The answer is a verbatim sentence with a citation. The 2025 handbook said 15 days, the 2026 one says 20. Superseded versions are excluded from retrieval, and the note says which version was used." |
| 1:00 | Click the source chip. | "The source viewer loads the stored chunk and highlights the quote. The backend checked that this quote really exists in the chunk before saving the citation." |
| 1:30 | Ask *What is the salary band for a Senior Data Engineer?* | "Alex can't read the HR compensation document, so the copilot abstains. The ACL is applied inside both the SQL query and the Qdrant filter, before ranking, and every candidate is re-checked in PostgreSQL." |
| 2:00 | Switch to **Priya Shah (HR)** and ask the same question. | "Same question, HR role, and now it answers with a citation." |
| 2:30 | Ask *What is the dress code for the Paris office?* | "Out-of-corpus question: it abstains and gives the reason rather than guessing." |
| 2:50 | Switch to **Kim Novak (KB Admin)** → Documents → click *Vendor Onboarding FAQ*. | "This document contains a simulated prompt-injection paragraph. Ingestion flags it, and flagged paragraphs are never used as answer text." |
| 3:20 | Upload a new Travel Policy version (family `travel-policy`, hotel limit $350). Switch back to Alex, ask about the high-cost-city hotel limit. | "Publishing into an existing family creates version 2 and supersedes version 1; answers change immediately." |
| 4:00 | Usage dashboard. | "Every number here comes from stored rows: questions, abstention rate, latency, verified citations, feedback, flagged content." |
| 4:30 | Evaluation → *Run evaluation now*. | "40 labelled questions through the live pipeline. Recall@6 100%, abstention accuracy 92.5% with zero false answers and zero cross-role leaks. The three misses are paraphrases the hashing embeddings can't match — the next step would be a semantic embedding model." |
