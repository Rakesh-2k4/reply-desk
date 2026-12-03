# Reply Desk — Multi-Tenant Self-Improving AI Customer Support

An AI customer support helper built for small businesses. Each business gets an isolated workspace, a vector-powered Knowledge Brain, a public chat widget with inline source citations, human escalation with email delivery + retry tracking, and an owner-only answer rating loop (`lessons`) that improves future replies automatically.

## AI Models Used (Exact Identifiers)
- **Reasoning / Chat Model:** `gemini-3.5-flash-lite` (configured via `LLM_MODEL` in `.env`)
- **Embedding Model:** `gemini-embedding-001` (768-dimensional vectors, configured via `EMBEDDING_MODEL` in `.env`)

## Bonus Features Summary
- **Bonus A (Website Chat Box Embed):** Added `/embed/{slug}.js` and a 1-line `<script>` snippet on the dashboard so owners can embed the chat widget on any website.
- **Bonus B (Match Score Threshold):** Added per-business `min_match_score` in Settings and match score tracking so low-confidence answers route to Pending instead of returning a weak answer.
- **Bonus C (Watched Web Page & Diffs):** Added `watched_urls` tracking with refresh checks that compute text diffs and re-embed updated pages into the Knowledge Brain.
- **Bonus D (Weekly Pending Report by Topic):** Added a weekly pending questions report grouped by topic with one-click "Add to Brain" promotion.
- **Bonus E (Chat Search & CSV Export):** Added keyword and date-range chat filtering on the dashboard plus `/chats/export.csv` download.

## Day-by-Day Build Roadmap
- **Day 1 — Architecture, Multi-Tenant Schema & Auth:** Designed the PostgreSQL + `pgvector` schema (`businesses`, `knowledge_chunks`, `chat_messages`, `pending_questions`, `lessons`, `watched_urls`) with `business_id` isolation, implemented owner signup/login with PBKDF2 password hashing and required `SECRET_KEY` session security.
- **Day 2 — Knowledge Brain Ingestion & Vector Search:** Built text and URL ingestion with chunking (`600` chars, `80`-char overlap), generated 768-dimensional embeddings using `gemini-embedding-001`, and implemented cosine similarity retrieval scoped strictly per `business_id`.
- **Day 3 — Grounded Public Chat & Inline Source Citations:** Created `/chat/{slug}` and `/api/chat/{slug}` powered by `gemini-3.5-flash-lite`, grounding responses strictly in retrieved Brain chunks with visible source excerpts and safe fallback when context is missing.
- **Day 4 — Escalation Queue, SMTP Email Delivery & Brain Promotion:** Added `pending_questions` escalation for unanswered queries, customer email capture scoped by business, SMTP reply dispatch with delivery status/retry tracking, and one-click promotion of owner replies into the Knowledge Brain.
- **Day 5 — Owner Rating Loop (`lessons`) & Self-Improvement:** Implemented Good/Bad owner ratings on chat responses, storing corrected answers in `lessons` and prioritizing lesson similarity checks before standard Brain retrieval, plus an Old vs. New re-ask comparison.
- **Day 6 — Tenant Isolation Testing, Cloud Deployment & Documentation:** Wrote automated isolation tests (`test_isolation.py`) and bonus feature tests (`test_bonus.py`), deployed to Render with managed PostgreSQL + `pgvector`, documented production issues in `WHAT_BROKE.md`, and verified all end-to-end workflows.

## Live Link & Test Login
- **Live App URL:** https://reply-desk-14ie.onrender.com
- **Test Owner Email:** `testowner@apexdental.com`
- **Test Owner Password:** `DemoPass123!`
- **Second Test Owner Email:** `testowner2@fitnesshub.com`
- **Second Test Owner Password:** `DemoPass123!`

## Troubleshooting Log
- [What Broke and How I Fixed It](./WHAT_BROKE.md)
