# Reply Desk — Multi-Tenant Self-Improving AI Customer Support

An AI customer support helper built for small businesses. Each business gets an isolated workspace, a vector-powered Knowledge Brain, a public chat widget with inline source citations, human escalation with email delivery + retry tracking, and an owner-only answer rating loop (`lessons`) that improves future replies automatically.

## AI Models Used (Exact Identifiers)
* **Reasoning / Chat Model:** `gemini-2.5-flash` (configured via `LLM_MODEL` in `.env`)
* **Embedding Model:** `text-embedding-004` (768-dimensional vectors, configured via `EMBEDDING_MODEL` in `.env`)

## Database Schema (`PostgreSQL + pgvector`)
Every table enforces tenant isolation via `business_id`.

### 1. `businesses`
| Column | Type | Notes |
| :--- | :--- | :--- |
| `id` | `UUID` (PK) | Unique workspace ID |
| `name` | `TEXT` | Business display name |
| `slug` | `TEXT` (UNIQUE) | Public chat URL slug (`/chat/{slug}`) |
| `owner_email` | `TEXT` (UNIQUE) | Owner login email |
| `password_hash` | `TEXT` | Bcrypt password hash |
| `created_at` | `TIMESTAMPTZ` | Creation timestamp |

### 2. `knowledge_chunks`
| Column | Type | Notes |
| :--- | :--- | :--- |
| `id` | `UUID` (PK) | Chunk ID |
| `business_id` | `UUID` (FK -> `businesses.id`) | Tenant isolation key |
| `source_type` | `TEXT` | `'text'`, `'url'`, or `'pending_promoted'` |
| `source_label` | `TEXT` | Title or source URL |
| `content` | `TEXT` | Chunked text content |
| `embedding` | `VECTOR(768)` | `text-embedding-004` vector |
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
* **Live App URL:** *(Will be added after Render deploy)*
* **Test Owner Email:** `owner@apexdental.com`
* **Test Owner Password:** `DemoPass123!`

## What Broke and How I Fixed It
1. **GitHub 403 Cached Credential Conflict:** Pushing to `Rakesh-2k4/reply-desk` initially failed with HTTP 403 because Windows Credential Manager cached an older GitHub account. Fixed by clearing `git:https://github.com` in Windows Credential Manager and re-authorizing under `Rakesh-2k4`.
2. **PowerShell Execution Policy:** Activating `venv` initially failed due to Windows default `Restricted` script execution policy. Fixed with `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser`.

## Troubleshooting Log
- [What Broke and How I Fixed It](./WHAT_BROKE.md)

