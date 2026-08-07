# DocuMind 

A RAG (Retrieval-Augmented Generation) application that lets you upload a PDF and ask natural-language questions about it. Answers are generated strictly from the document's own content — the model is explicitly instructed not to fall back on outside knowledge, so it says "I don't know" rather than making something up.

---

## What it does

- **Semantic search, not keyword search** — documents are chunked and embedded with `SentenceTransformer`, so a question about "termination" can match a chunk that only says "end of agreement."
- **Grounded answers** — retrieved chunks are injected into a prompt that explicitly restricts Gemini 2.5 Flash to the provided context, with a fixed refusal string when nothing relevant is found.
- **One vector collection per document** — each upload gets its own ChromaDB collection, keyed by `doc_id`, so retrieval never crosses between unrelated documents.
- **Persistent chat history** — every question/answer pair is stored in PostgreSQL against the document it belongs to.
- **User-scoped everything** — documents and chat history are only visible to the user who uploaded them; every route checks ownership before returning or mutating data.
- **Dual authentication** — email/password (Argon2-hashed) or Google OAuth 2.0, both issuing the same JWT format.
- **Dark/light theme**, persisted client-side.

---

## Tech stack

**Backend**
- Python 3.12, FastAPI
- PostgreSQL via `asyncpg` — raw SQL, no ORM
- ChromaDB (persistent, on-disk vector store)
- `sentence-transformers` (`all-MiniLM-L6-v2`) for embeddings
- Google Gemini API (`google-genai`, `gemini-2.5-flash`)
- PyMuPDF (`fitz`) for PDF text extraction
- `PyJWT` for stateless auth, `argon2-cffi` for password hashing
- `httpx` for the Google OAuth token exchange

**Frontend**
- React + Vite
- React Router
- Axios, with a shared client that attaches the JWT via a request interceptor and clears it on a 401
- Context API for app state (`DocContext` for the active document, `ThemeContext` for dark/light mode)

**Infra**
- Docker Compose — separate dev and prod compose files
- Nginx reverse proxy in prod, TLS certs mounted read-only
- `pydantic-settings` for environment-driven config

---

## How retrieval actually works

This is worth spelling out because the chunking and retrieval choices aren't visible from the route code alone.

- **Chunking** (`pdfParser.chunk_txt`) splits extracted text into fixed 500-character windows with a 50-character overlap, sliding forward by `piece_size - piece_overlap` each time. The overlap exists so a sentence that gets cut mid-thought in one chunk still appears intact in the next one.
- **Embedding + storage** (`vectorStore.embed_store`) happens once, at upload time — not per question. Each chunk is embedded and written into a ChromaDB collection named after the document's `doc_id`, so collections never mix content across documents.
- **Retrieval** (`vectorStore.retrieve_chunks`) embeds the incoming question and does a cosine-similarity query against that single collection, returning the top 5 chunks (`TOP_K_RES`). This is why questions are always scoped to one `doc_id` — there's currently no cross-document search.
- **Generation** (`llm.get_llm_ans`) builds a prompt that concatenates the retrieved chunks under a `DOCUMENT CONTEXT` header and instructs Gemini to answer only from that context, with automatic retry/backoff if Gemini returns a 429.

---

## Project structure

```
Backend/
├── app.py                 # FastAPI entrypoint, lifespan (DB init, dirs), CORS, routers
├── config.py               # Settings (env-driven via pydantic-settings)
├── schemas.py               # Document/Chat Pydantic schemas
├── routes/
│   ├── auth.py              # Register, login, Google OAuth, /me
│   ├── doc.py                # Upload, list, delete — all user-scoped
│   └── chat.py                # Ask, chat history — ownership-checked via doc_id
├── utils/
│   ├── database.py            # asyncpg pool + table creation
│   ├── jwt_utils.py            # JWT create/decode, get_user_id dependency
│   ├── auth_schemas.py         # Register/Login/Token schemas
│   ├── pdfParser.py             # Text extraction + chunking
│   ├── vectorStore.py            # ChromaDB client, embed/retrieve
│   └── llm.py                     # Prompt construction + Gemini call
├── Dockerfile
└── requirements.txt

Frontend/
└── src/
    ├── api/index.js            # Axios instance + interceptors + all API calls
    ├── context/
    │   ├── DocContext.jsx        # Active document (id, name, chunk count)
    │   └── themeContext.jsx       # Dark/light mode
    ├── Components/
    │   ├── Navbar.jsx, UploadBox.jsx, ChatWindow.jsx
    │   ├── MessageBubble.jsx, InputBar.jsx
    │   └── Sections/               # Hero, Feature, Pricing, Testimonials, Contact, Footer, Tag
    ├── pages/
    │   ├── LandingPage.jsx, LoginPage.jsx, SignupPage.jsx
    │   ├── HomePage.jsx (upload)
    │   └── ChatPage.jsx
    ├── App.jsx
    └── main.jsx
docker-compose.yml            # Local dev
docker-compose.prod.yml        # Production overlay (nginx, no exposed ports)
.env                             # Not committed
```

---

## Data model

Three tables, created directly by `database.create_tables()` on startup (no migration tool):

| Table | Purpose |
|---|---|
| `users` | Accounts — name, email (unique), nullable `password_hash` (null for Google-only accounts), nullable unique `google_id` |
| `documents` | One row per upload — `doc_id` (PK), `user_id` (FK, cascade delete), filename, file path, chunk/char counts |
| `chat_history` | One row per Q&A — `doc_id` (FK, cascade delete), question, answer, chunks used |

Notable design choices:
- `doc_id` is the join key between Postgres metadata and the ChromaDB collection holding that document's vectors — deleting a document deletes both.
- Foreign keys cascade sensibly: deleting a user cascades to their documents; deleting a document cascades to its chat history.
- Indexes exist on `users.email`, `users.google_id`, and `documents.user_id` for the lookups each route actually performs.

---


## API overview

**Auth** (`auth.py`)
| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/api/auth/register` | No | Create an account, returns a JWT |
| POST | `/api/auth/login` | No | Log in, returns a JWT |
| GET | `/api/auth/google` | No | Redirects to Google's consent screen |
| GET | `/api/auth/google/callback` | No | Handles the callback, redirects to frontend with `?token=` |
| GET | `/api/auth/me` | Yes | Current user's profile |

**Documents** (`doc.py`)
| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/api/doc/upload` | Yes | Upload a PDF, index it, returns `doc_id` |
| GET | `/api/doc/` | Yes | List the current user's documents |
| DELETE | `/api/doc/{doc_id}` | Yes | Delete a document and its vector collection |

**Chat** (`chat.py`)
| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/api/chat/ask` | Yes | Ask a question about a document |
| GET | `/api/chat/history/{doc_id}` | Yes | Get chat history for a document |
| DELETE | `/api/chat/history/{doc_id}` | Yes | Clear chat history for a document |

**Health**
| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/health` | Liveness check |

Authenticated routes expect `Authorization: Bearer <token>`.

---

## Security notes

- Passwords are hashed with Argon2, with an automatic rehash on login if the stored hash's parameters are outdated.
- JWTs are signed with HS256 and expire after 7 days by default (`JWT_EXP_MIN`).
- Every document and chat route checks `documents.user_id` against the authenticated user before returning or mutating anything — there's no endpoint that returns another user's data by guessing an ID.
- A missing or invalid document lookup returns a plain 404 rather than a 403, so an attacker probing IDs can't distinguish "doesn't exist" from "belongs to someone else."
- Google OAuth accounts are matched by `google_id` first, then `email`, and linked automatically on first login.

---

## Known gaps

- **The Google OAuth redirect target is hardcoded, not environment-driven:**
  ```python
  frontend_url = f"http://localhost:5173/app?token={jwt_token}"
  ```
  in `auth.py`'s `google_callback`. This works for local dev but will silently send users to `localhost:5173` even in a deployed environment. Should be read from a `FRONTEND_URL` setting instead.
- **No refresh-token flow.** The JWT is stateless with a fixed 7-day expiry — once it lapses, the user is silently logged out on their next action rather than being transparently re-authenticated.
- **Frontend field-name mismatch:** `ChatPage.jsx` reads `data.chunk_used` from the ask response, but `AskResponse` actually returns `chunks_used` (with an `s`). The chunk count shown under each answer will always be `undefined` until this is aligned.
- **No automated tests.**
- **No rate limiting** on `/chat/ask` beyond Gemini's own `429` backoff — a user could exhaust their Gemini quota by spamming questions.
- **ChromaDB collections aren't garbage-collected** if a `documents` row is ever removed outside the API (e.g. direct DB access) — the vector collection would be orphaned.
- **Landing page pricing/testimonials are illustrative**, not connected to real billing or real user feedback.

---

## Roadmap

- [ ] Make the OAuth redirect target configurable via `FRONTEND_URL`
- [ ] Implement refresh tokens + silent re-auth on the frontend
- [ ] Fix the `chunk_used`/`chunks_used` field mismatch
- [ ] Add automated tests (backend routes at minimum)
- [ ] Rate limit `/chat/ask` per user
- [ ] Multi-document chat (ask across more than one file at a time)
- [ ] Stream Gemini responses instead of blocking on the full generation

---
