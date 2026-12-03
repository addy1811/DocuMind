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

## Requirements
 
### Functional
 
- Register/login with email + password or Google OAuth 2.0
- Upload a PDF and index it for semantic search
- Ask questions about one document; answers come only from that document
- Persist and view chat history per document
- List and delete documents (removes metadata, chat history, and vectors)
### Non-functional
 
| Concern | Target |
| --- | --- |
| Isolation | A user can never read or infer another user's documents or chats |
| Grounding | Answers use only retrieved context; otherwise a fixed "I don't know" |
| Latency | Query path dominated by the LLM call; embedding and retrieval stay small |
| Availability | Single-node deployment today; stateless API is the path to replicas |
| Operability | Environment-driven config, reproducible via Docker Compose |
---

## High-level architecture (as built)
 
```mermaid
flowchart LR
    U["User browser"] -->|HTTPS| N["Nginx reverse proxy (prod)"]
    N --> FE["React + Vite SPA"]
    N -->|"/api/*"| API["FastAPI backend"]
 
    API -->|"asyncpg, raw SQL"| PG[("PostgreSQL<br/>users, documents, chat_history")]
    API -->|"embed and query"| CH[("ChromaDB<br/>one collection per document")]
    API -->|"save PDF"| FS[("Uploads volume")]
    API -->|"grounded prompt"| GM["Gemini 2.5 Flash"]
    API -->|"code exchange (httpx)"| GO["Google OAuth 2.0"]
    API -.->|"in-process"| EM["SentenceTransformer<br/>all-MiniLM-L6-v2"]
```
 
| Component | Tech | Responsibility |
| --- | --- | --- |
| SPA | React, Vite, React Router, Axios | Auth screens, upload, chat UI; JWT attached by an Axios interceptor, cleared on 401 |
| API | FastAPI (Python 3.12) | Auth, document lifecycle, RAG orchestration |
| Relational store | PostgreSQL via asyncpg | Users, document metadata, chat history |
| Vector store | ChromaDB (persistent, on disk) | Chunk embeddings; one collection per `doc_id` |
| Embedding model | `all-MiniLM-L6-v2` (384-d) | Chunk and query embeddings, run locally in the API process |
| LLM | Gemini 2.5 Flash | Answer generation from retrieved context only |
| Edge | Nginx | TLS termination and reverse proxy in prod; certs mounted read-only |
 
---
 
## Application architecture
 
### Backend layers
 
```mermaid
flowchart TB
    subgraph Routes["Routes (HTTP layer)"]
        A["auth.py"]
        D["doc.py"]
        C["chat.py"]
    end
    subgraph Services["Utils (domain and infrastructure)"]
        J["jwt_utils<br/>get_user_id dependency"]
        P["pdfParser<br/>extract + chunk_txt"]
        V["vectorStore<br/>embed_store / retrieve_chunks"]
        L["llm<br/>prompt build + Gemini call"]
        DB["database<br/>asyncpg pool + create_tables"]
    end
    A --> J
    A --> DB
    D --> J
    D --> P
    D --> V
    D --> DB
    C --> J
    C --> V
    C --> L
    C --> DB
    CFG["config.py<br/>pydantic-settings"] -.-> Routes
    CFG -.-> Services
```
 
Design rules in the current code:
 
- Every protected route depends on `get_user_id`, which decodes the JWT and yields the user id.
- Every document/chat route verifies `documents.user_id` against that id before doing any work.
- `doc_id` is the join key across Postgres, ChromaDB, and the uploads volume.
- App startup (FastAPI lifespan) creates tables and required directories.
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
## Database architecture

###  Relational model
 
```mermaid
erDiagram
    USERS ||--o{ DOCUMENTS : owns
    DOCUMENTS ||--o{ CHAT_HISTORY : has
 
    USERS {
        int id PK
        string name
        string email UK "indexed"
        string password_hash "nullable, null for Google-only"
        string google_id UK "nullable, indexed"
    }
    DOCUMENTS {
        string doc_id PK "also the ChromaDB collection name"
        int user_id FK "ON DELETE CASCADE, indexed"
        string filename
        string file_path
        int chunk_count
        int char_count
    }
    CHAT_HISTORY {
        int id PK
        string doc_id FK "ON DELETE CASCADE"
        string question
        string answer
        int chunks_used
    }
```
 
> Column names and types are reconstructed from the README. Check them against `utils/database.py` before publishing.
 
Notable choices:
 
- `password_hash` and `google_id` are both nullable, so one `users` table serves both login methods.
- Deleting a user cascades to documents; deleting a document cascades to chat history.
- Raw SQL with an asyncpg pool: no ORM overhead, explicit queries, explicit indexes.
- Schema is created on startup with no migration tool (see 10 and 11).


## Key flows
 
### Upload and indexing
 
```mermaid
sequenceDiagram
    actor U as User
    participant FE as React SPA
    participant API as FastAPI (doc.py)
    participant FS as Uploads volume
    participant CH as ChromaDB
    participant PG as PostgreSQL
 
    U->>FE: Select PDF
    FE->>API: POST /api/doc/upload (Bearer JWT, multipart)
    API->>API: get_user_id validates JWT
    API->>FS: Save file
    API->>API: PyMuPDF extracts text
    API->>API: chunk_txt (500 chars, 50 overlap)
    API->>CH: embed_store (collection = doc_id)
    API->>PG: INSERT documents row
    API-->>FE: doc_id, chunk count
```
 
Embedding happens once, at upload time. Questions never re-embed the document.

### Question answering (RAG)
 
```mermaid
sequenceDiagram
    participant FE as React SPA
    participant API as FastAPI (chat.py)
    participant PG as PostgreSQL
    participant CH as ChromaDB
    participant LLM as Gemini 2.5 Flash
 
    FE->>API: POST /api/chat/ask (doc_id + question)
    API->>PG: Ownership check (doc_id, user_id)
    alt not found or not owner
        API-->>FE: 404
    end
    API->>CH: Embed question, cosine top-5 in collection doc_id
    CH-->>API: 5 chunks
    API->>LLM: Prompt = rules + DOCUMENT CONTEXT + question
    LLM-->>API: Answer (backoff and retry on 429)
    API->>PG: INSERT chat_history
    API-->>FE: answer, chunks_used
```
 
Grounding is enforced by the prompt: the model may use only the supplied context and must return a fixed refusal string when the context doesn't contain the answer.
 
### Google OAuth login
 
```mermaid
sequenceDiagram
    actor U as User
    participant FE as React SPA
    participant API as FastAPI (auth.py)
    participant G as Google OAuth
    participant PG as PostgreSQL
 
    U->>FE: Continue with Google
    FE->>API: GET /api/auth/google
    API-->>U: 302 to Google consent screen
    U->>G: Approve
    G-->>API: GET /api/auth/google/callback?code=...
    API->>G: Exchange code for tokens (httpx)
    G-->>API: Profile (google_id, email, name)
    API->>PG: Match by google_id, else email, link or create
    API-->>U: 302 to frontend /app?token=JWT
```
 
Email/password login issues the same JWT format, so downstream code doesn't care how the user authenticated.
 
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

## Deployment architecture
 
```mermaid
flowchart TB
    subgraph Host["Single host (Docker Compose, prod overlay)"]
        N["nginx<br/>80/443, TLS certs mounted read-only"]
        API["backend container<br/>FastAPI + embedding model"]
        PG[("postgres container")]
        V1[("volume: chroma data")]
        V2[("volume: uploads")]
        V3[("volume: pg data")]
    end
    Internet --> N
    N --> API
    API --> PG
    API --- V1
    API --- V2
    PG --- V3
    API --> Gemini["Gemini API"]
    API --> Google["Google OAuth"]
```
 
- `docker-compose.yml` is for local dev; `docker-compose.prod.yml` overlays Nginx and removes directly exposed ports.
- Configuration is injected through environment variables (`pydantic-settings`).
- Backend state lives in volumes (Chroma data, uploads, Postgres data), so a container restart loses nothing.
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
