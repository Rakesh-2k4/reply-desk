# Reply Desk — Multi-Tenant Self-Improving AI Customer Support

An AI customer support helper built for small businesses. Each business gets an isolated workspace, a vector-powered Knowledge Brain, a public chat widget with inline source citations, human escalation with email delivery + retry tracking, and an owner-only answer rating loop (`lessons`) that improves future replies automatically.

## AI Models Used (Exact Identifiers)
- **Reasoning / Chat Model:** `gemini-3.5-flash-lite` (configured via `LLM_MODEL` in `.env`)
- **Embedding Model:** `gemini-embedding-001` (768-dimensional vectors, configured via `EMBEDDING_MODEL` in `.env`)

## Day-by-Day Build Roadmap
- **Day 1 — Architecture, Multi-Tenant Schema & Auth:** Designed the PostgreSQL + `pgvector` schema (`businesses`, `knowledge_chunks`, `chat_messages`, `pending_questions`, `lessons`) with `business_id` isolation, implemented owner signup/login with PBKDF2 password hashing and required `SECRET_KEY` session security.
- **Day 2 — Knowledge Brain Ingestion & Vector Search:** Built text and URL ingestion with chunking (`600` chars, `80`-char overlap), generated 768-dimensional embeddings using `gemini-embedding-001`, and implemented cosine similarity retrieval scoped strictly per `business_id`.
- **Day 3 — Grounded Public Chat & Inline Source Citations:** Created `/chat/{slug}` and `/api/chat/{slug}` powered by `gemini-3.5-flash-lite`, grounding responses strictly in retrieved Brain chunks with visible source excerpts and safe fallback when context is missing.
- **Day 4 — Escalation Queue, SMTP Email Delivery & Brain Promotion:** Added `pending_questions` escalation for unanswered queries, customer email capture scoped by business, SMTP reply dispatch with delivery status/retry tracking, and one-click promotion of owner replies into the Knowledge Brain.
- **Day 5 — Owner Rating Loop (`lessons`) & Self-Improvement:** Implemented Good/Bad owner ratings on chat responses, storing corrected answers in `lessons` and prioritizing lesson similarity checks before standard Brain retrieval, plus an Old vs. New re-ask comparison.
- **Day 6 — Tenant Isolation Testing, Cloud Deployment & Documentation:** Wrote automated isolation tests (`test_isolation.py`), deployed to Render with managed PostgreSQL + `pgvector`, documented production issues in `WHAT_BROKE.md`, and verified all end-to-end workflows.

## Database Schema (`PostgreSQL + pgvector`)
Every table enforces tenant isolation via `business_id`.

### 1. `businesses`
| Column | Type | Notes |
| :--- | :--- | :--- |
| `id` | `UUID` (PK) | Unique workspace ID |
| `name` | `TEXT` | Business display name |
| `slug` | `TEXT` (UNIQUE) | Public chat URL slug (`/chat/{slug}`) |
| `owner_email` | `TEXT` (UNIQUE) | Owner login email |
| `password_hash` | `TEXT` | PBKDF2 password hash |
| `created_at` | `TIMESTAMPTZ` | Creation timestamp |

### 2. `knowledge_chunks`
| Column | Type | Notes |
| :--- | :--- | :--- |
| `id` | `UUID` (PK) | Chunk ID |
| `business_id` | `UUID` (FK -> `businesses.id`) | Tenant isolation key |
| `source_type` | `TEXT` | `'text'`, `'url'`, or `'pending_promoted'` |
| `source_label` | `TEXT` | Title or source URL |
| `content` | `TEXT` | Chunked text content |
| `embedding` | `VECTOR(768)` | `gemini-embedding-001` vector |
| `created_at` | `TIMESTAMPTZ` | Creation timestamp |

### 3. `chat_messages`
| Column | Type | Notes |
| :--- | :--- | :--- |
| `id` | `UUID` (PK) | Message ID |
| `business_id` | `UUID` (FK -> `businesses.id`) | Tenant isolation key |
| `customer_question` | `TEXT` | User query |
| `ai_answer` | `TEXT` | Generated or lesson-matched answer |
| `source_chunk_id` | `UUID` (FK -> `knowledge_chunks.id`) | Cited Brain chunk (nullable) |
| `source_excerpt` | `TEXT` | Exact snippet or lesson label shown to customer |
| `rating` | `TEXT` | `'good'`, `'bad'`, or `NULL` |
| `created_at` | `TIMESTAMPTZ` | Creation timestamp |

### 4. `pending_questions`
| Column | Type | Notes |
| :--- | :--- | :--- |
| `id` | `UUID` (PK) | Pending ticket ID |
| `business_id` | `UUID` (FK -> `businesses.id`) | Tenant isolation key |
| `customer_question` | `TEXT` | Unanswered customer question |
| `customer_email` | `TEXT` | Customer email for reply delivery |
| `owner_reply` | `TEXT` | Reply written by business owner |
| `status` | `TEXT` | `'pending'`, `'sent'`, or `'failed'` |
| `email_error` | `TEXT` | Exact SMTP failure reason if failed |
| `retry_count` | `INT` | Number of send attempts |
| `promoted_to_brain` | `BOOLEAN` | Whether added to `knowledge_chunks` |
| `created_at` | `TIMESTAMPTZ` | Creation timestamp |

### 5. `lessons`
| Column | Type | Notes |
| :--- | :--- | :--- |
| `id` | `UUID` (PK) | Lesson ID |
| `business_id` | `UUID` (FK -> `businesses.id`) | Tenant isolation key (never shared across businesses) |
| `chat_message_id` | `UUID` (UNIQUE, FK -> `chat_messages.id`) | Ensures re-rating updates existing lesson (`ON CONFLICT`) |
| `question_pattern` | `TEXT` | Original customer question |
| `question_embedding` | `VECTOR(768)` | Embedding for lesson-first similarity lookup |
| `bad_answer` | `TEXT` | Original incorrect AI response |
| `right_answer` | `TEXT` | Owner-provided verified answer |
| `updated_at` | `TIMESTAMPTZ` | Last update timestamp |

## Live Link & Test Login
- **Live App URL:** https://reply-desk-14ie.onrender.com
- **Test Owner Email:** `testowner@apexdental.com`
- **Test Owner Password:** `DemoPass123!`
- **Second Test Owner Email:** `testowner2@fitnesshub.com`
- **Second Test Owner Password:** `DemoPass123!`

## Troubleshooting Log
- [What Broke and How I Fixed It](./WHAT_BROKE.md)

