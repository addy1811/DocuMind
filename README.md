# DocuMind

A RAG (Retrieval-Augmented Generation) application: upload a PDF, ask questions in plain language, and get answers that come **only from that document**, with the page cited for every fact. If the document does not contain the answer, DocuMind says so instead of guessing.

> The design goal is not "call an LLM". It is an answer that is **grounded, cheap, safe and observable**. Every stage of the pipeline exists to serve one of those four jobs. The full reasoning is in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## What it does

- **Grounded, cited answers**: Claude answers strictly from the retrieved excerpts and cites the page like `(p. 3)`. Citations are checked in code: a page the model was never shown is removed or rejected.
- **Semantic + keyword search**: chunks are embedded with `SentenceTransformer` *and* indexed with BM25, then fused (reciprocal rank fusion). A question about "termination" matches text that only says "end of agreement", and an exact clause number still matches exactly.
- **Agentic answering**: the model can call tools (`search_document`, `get_page`) when the first excerpts are not enough, and must finish with a validated `submit_answer` call.
- **Cost control built in**: input guard, answer cache, relevance gate, model routing (small vs strong model), cascade on low confidence, and prompt caching. Several of these end a request with zero LLM calls.
- **Safety**: prompt-injection input filter, output checks (no leaked instructions, no invented citations), and PDF text treated as untrusted data.
- **One vector collection per document**: retrieval never crosses between documents.
- **Persistent chat history**: every question and answer is stored against its document.
- **User-scoped everything**: every route checks ownership; someone else's document looks exactly like a missing one (404).
- **Authentication**: email/password (Argon2) or Google OAuth 2.0, both issuing the same JWT.
- **Profile**: change your name and upload a profile picture (PNG, JPEG or WebP, checked by file bytes).
- **Interface**: black-and-white design with a dark and a light theme, a 3D hexagon background, and a profile menu (View profile, Log out) on the App page.
- **MCP server**: the same document index can be searched from Claude Desktop or Claude Code.

---

## Tech stack

**Backend**
- Python 3.12, FastAPI
- PostgreSQL via `asyncpg`: raw SQL, no ORM (Supabase in the current setup; any Postgres works)
- ChromaDB (persistent, on disk) as the vector *store*. Ranking is done exactly with NumPy, not by Chroma's approximate search.
- `sentence-transformers` (`all-MiniLM-L6-v2`) for embeddings, `rank_bm25` for keyword search
- Anthropic Claude API (`anthropic` SDK): a strong model for hard questions and a small model for simple lookups, configured in `config.py`
- PyMuPDF (`fitz`) for PDF text extraction
- `PyJWT` for auth, `argon2-cffi` for password hashing, `httpx` for the Google OAuth exchange
- `pydantic-settings` for environment-driven config
- `mcp` for the optional MCP server

**Frontend**
- React 19 + Vite, React Router, Axios (shared client with a JWT interceptor that clears the token on 401)
- `react-markdown` + `remark-gfm` for answers, `three.js` for the hexagon background
- **Fonts:** Instrument Serif (headlines), Inter (text and buttons), Geist Mono (labels and citations), all from Google Fonts
- **Icons:** [Lucide](https://lucide.dev) (`lucide-react`, ISC licence)
- Context API: `AuthContext` (user and session), `themeContext` (dark/light)
- One stylesheet per component, kept in a `styles/` folder next to it; shared design tokens live in `src/index.css`

**Infra**
- Docker (multi-stage image, CPU-only PyTorch, embedding model downloaded at build time, runs as a non-root user)
- Frontend on Vercel; backend on a small VPS behind Caddy (automatic HTTPS); Postgres on Supabase
- Local development with Docker Compose (`docker-compose.yml`); `docker-compose.prod.yml` is the earlier nginx overlay

---

## How a question is answered

```mermaid
flowchart TB
    Q["POST /api/chat/ask"] --> RL["Login + per-user rate limit"]
    RL --> IG{"Input guard"}
    IG -->|"injection pattern"| B["Fixed refusal, 0 tokens"]
    IG -->|"ok"| AC{"Answer cache"}
    AC -->|"hit"| C["Cached answer, 0 tokens"]
    AC -->|"miss"| RT["Retrieval: vector + BM25, exact"]
    RT --> RG{"Relevance gate"}
    RG -->|"closest chunk too far"| N["Not in the document, 0 tokens"]
    RG -->|"close enough"| RO["Router: simple or complex"]
    RO -->|"simple"| SM["Small model"]
    RO -->|"complex"| BM["Strong model + tools"]
    SM --> OG{"Output guard"}
    BM --> OG
    OG -->|"problem: retry once"| BM
    OG -->|"ok"| CAS{"Small model unsure?"}
    CAS -->|"yes: one retry"| BM
    CAS -->|"no"| R["Answer + sources + usage"]
```

| Stage | File | Job |
|---|---|---|
| Input guard | `utils/guardrails.py` | Blocks prompt-injection patterns and hidden characters before any cost is incurred |
| Answer cache | `utils/router.py` | Same question on the same document inside an hour costs nothing; cleared when the document is deleted |
| Retrieval | `utils/vectorStore.py` | Hybrid vector + BM25, exact search, neighbour chunks for lists that continue |
| Relevance gate | `utils/pipeline.py` | If even the closest chunk is far from the question, the answer is not in the document |
| Router | `utils/router.py` | Fact lookups go to the small model; comparisons and explanations go to the strong one |
| Agent loop | `utils/agent.py` | Plan, act (tools), check; at most 5 steps, and the last step forces `submit_answer` |
| Output guard | `utils/guardrails.py` | Rejects leaked instructions, invented page citations and answers with no citation |
| Cascade | `utils/pipeline.py` | The strong model is paid for only when the small one says "I am not sure" |

### Chunking (`utils/pdfParser.py`)
Text is split into sentence and list-item units, then packed into chunks of up to **1200 characters** (`PIECE_SIZE`) with about 15% overlap. A chunk never crosses a page, so every chunk can be cited as "page N". Wrapped PDF lines are rejoined, bullets and numbered items stay separate, and an oversized unit is cut at a space, never inside a word.

### Retrieval (`utils/vectorStore.py`)
- **Exact search.** Cosine distance to every chunk of the document, computed with NumPy. Chroma's approximate search was measured returning different chunks for identical data, so Chroma only stores; it does not rank.
- **Hybrid.** The vector ranking and the BM25 ranking are merged with reciprocal rank fusion; ties are broken by closeness in meaning and then by position, so results are repeatable.
- **Neighbours.** Chunks next to the two best hits (`NEIGHBORS = 2`) are added, because lists often continue in the next chunk or on the next page.
- **Optional reranker** (cross-encoder), off by default.

### Tools the model can use (`utils/llm.py`, `utils/agent.py`)
| Tool | Purpose |
|---|---|
| `search_document(query)` | Another semantic search, for a part of the question the first excerpts missed |
| `get_page(page)` | Read one whole page |
| `submit_answer(answer, pages, confidence)` | The only way to finish. Validated with pydantic; a bad answer is sent back as a tool error and retried once |

### Cost levers
Prompt caching on the stable prefix (tools and system prompt) plus a moving breakpoint on the conversation, the answer cache, model routing, the cascade, and the relevance gate. Per-request token counts and cost are returned in the response and logged.

---

## Project structure

```
Backend/
├── app.py                    # FastAPI entrypoint, lifespan (DB init, folders), CORS, routers
├── config.py                  # All settings, environment-driven (pydantic-settings)
├── schemas.py                  # Document and chat schemas
├── mcp_server.py                # MCP server: list_documents, search_document, get_page
├── entrypoint.sh                 # Fixes disk ownership, then runs the app as a non-root user
├── Dockerfile
├── routes/
│   ├── auth.py                 # Register, login, Google OAuth, /me, name and picture
│   ├── doc.py                   # Upload, list, delete (user-scoped)
│   └── chat.py                   # Ask, history (ownership-checked)
├── utils/
│   ├── pipeline.py              # The whole answer pipeline in one place
│   ├── agent.py                  # Tool loop with a hard step limit
│   ├── llm.py                     # System prompt, tool schemas, Claude client, usage and cost
│   ├── guardrails.py               # Input and output checks
│   ├── router.py                    # Model routing + answer cache
│   ├── vectorStore.py                # Chroma store, exact hybrid retrieval
│   ├── pdfParser.py                   # Text extraction + chunking
│   ├── llm_errors.py                   # Claude failures -> right HTTP status
│   ├── observability.py                 # One JSON log line per answer (never user text)
│   ├── ratelimit.py                      # Per-user limits for ask, upload, profile changes
│   ├── images.py                          # Avatar type from file bytes
│   ├── database.py                         # asyncpg pool (retry, cleaned DSN), table creation
│   ├── jwt_utils.py, auth_schemas.py
├── evals/                       # make_dataset, run_evals, check_stability, smoke
└── tests/                        # Offline tests (no API key, no network)

Frontend/
├── index.html, vercel.json, package.json
├── public/favicon.png
└── src/
    ├── api/index.js              # Axios instance, interceptors, all API calls
    ├── assets/                    # Logo (light and dark artwork)
    ├── context/                    # AuthContext, themeContext
    ├── lib/                         # citations, hexGrid, hexScene (3D background)
    ├── components/
    │   ├── Navbar, Logo, Avatar, ProfileMenu, ThemeToggle, GoogleIcon
    │   ├── UploadBox, DocumentList, MessageBubble, InputBar, ChatWindow, HexBackground
    │   ├── sections/               # Hero, Feature, Testimonials, Pricing, Contact, Footer, Tag
    │   └── styles/                  # One .css file per component
    ├── pages/
    │   ├── LandingPage, LoginPage, SignupPage, HomePage, ChatPage, ProfilePage
    │   └── styles/
    ├── index.css                     # Design tokens, buttons, forms, shared utilities
    └── App.jsx, main.jsx

docs/ARCHITECTURE.md              # How Claude is used and why, decision by decision
CLAUDE.md                          # Project rules and commands for Claude Code
.claude/                            # Claude Code permissions and slash commands
.mcp.json                            # Registers the MCP server
docker-compose.yml                   # Local development
docker-compose.vps.yml                # Server deployment: backend + Caddy
Caddyfile                              # HTTPS reverse proxy for the server
.env.example                            # Template for the server's .env (the real .env is never committed)
```

---

## Requirements

### Functional
- Register and log in with email and password, or Google OAuth 2.0
- Upload a PDF (up to 16 MB) and index it for search
- Ask questions about one document; answers come only from it and cite their pages
- View and clear chat history per document
- List and delete documents (removes metadata, chat history, file and vectors)
- Edit your name and profile picture

### Non-functional
| Concern | Target |
|---|---|
| Isolation | A user can never read or infer another user's documents or chats |
| Grounding | Answers use only retrieved text, cite real pages, otherwise a fixed "not in the document" |
| Cost | Cheapest check first; the LLM is the last step, and the strong model is used only when needed |
| Reliability | Claude outages, rate limits and timeouts return clear status codes, never raw errors |
| Observability | One structured log line per answer: latency, route, tokens, cost, cache hit |
| Availability | Single worker by design (in-memory cache, limiter and index); see Known gaps |

---

## High-level architecture

```mermaid
flowchart LR
    U["User browser"] -->|HTTPS| V["Vercel: React SPA"]
    V -->|"/api/* rewrite"| CD["Caddy (HTTPS)"]
    CD --> API["FastAPI backend"]

    API -->|"asyncpg, raw SQL"| PG[("PostgreSQL<br/>users, documents, chat_history")]
    API -->|"vectors and passages"| CH[("ChromaDB<br/>one collection per document")]
    API -->|"PDFs and avatars"| FS[("Data volume")]
    API -->|"grounded prompt + tools"| CL["Claude API"]
    API -->|"code exchange (httpx)"| GO["Google OAuth 2.0"]
    API -.->|"in-process"| EM["SentenceTransformer<br/>all-MiniLM-L6-v2"]
    MCP["MCP client: Claude Desktop / Code"] -.->|"stdio"| MS["mcp_server.py"]
    MS -.-> CH
```

| Component | Tech | Responsibility |
|---|---|---|
| SPA | React, Vite, Router, Axios | Screens; JWT attached by an interceptor and cleared on 401 |
| API | FastAPI | Auth, document lifecycle, the answer pipeline |
| Relational store | PostgreSQL (asyncpg) | Users, document metadata, chat history |
| Vector store | ChromaDB (on disk) | Passages and embeddings; one collection per `doc_id` |
| Embeddings | `all-MiniLM-L6-v2` (384-d) | Run locally in the API process |
| LLM | Claude (strong + small model) | Answers from retrieved context only |
| Edge | Caddy | HTTPS certificates and reverse proxy |

---

## Application architecture

```mermaid
flowchart TB
    subgraph Routes["Routes (HTTP layer)"]
        A["auth.py"]
        D["doc.py"]
        C["chat.py"]
    end
    subgraph Pipeline["Answer pipeline"]
        PL["pipeline.py"]
        AG["agent.py"]
        GR["guardrails.py"]
        RT["router.py"]
        LL["llm.py"]
    end
    subgraph Infra["Infrastructure"]
        J["jwt_utils"]
        RL["ratelimit"]
        P["pdfParser"]
        V["vectorStore"]
        DB["database"]
        OB["observability + llm_errors"]
    end
    A --> J
    A --> RL
    A --> DB
    D --> J
    D --> RL
    D --> P
    D --> V
    D --> DB
    C --> RL
    C --> PL
    C --> OB
    C --> DB
    PL --> GR
    PL --> RT
    PL --> AG
    AG --> LL
    AG --> V
    CFG["config.py"] -.-> Routes
    CFG -.-> Pipeline
```

Design rules in the code:
- Every protected route depends on `get_user_id` (or a rate-limit dependency that includes it).
- Every document and chat route verifies `documents.user_id` before doing any work.
- `doc_id` is the join key across Postgres, ChromaDB and the data volume.
- Startup (FastAPI lifespan) creates the tables and folders.
- Claude errors pass through `llm_errors.to_http_error`; no raw exception text reaches a client.

---

## Data model

Three tables, created by `database.create_tables()` on startup (no migration tool):

| Table | Purpose |
|---|---|
| `users` | Accounts: name, unique email, nullable `password_hash` (null for Google-only), nullable unique `google_id`, `avatar_url`, timestamps |
| `documents` | One row per upload: `doc_id` (PK), `user_id` (FK, cascade), filename, file path, chunk and character counts |
| `chat_history` | One row per question and answer: `doc_id` (FK, cascade), question, answer, chunks used |

```mermaid
erDiagram
    USERS ||--o{ DOCUMENTS : owns
    DOCUMENTS ||--o{ CHAT_HISTORY : has

    USERS {
        text id PK "UUID"
        text name
        text email UK "indexed"
        text password_hash "nullable, null for Google-only"
        text google_id UK "nullable, indexed"
        text avatar_url "nullable"
        timestamptz created_at
        timestamptz updated_at
    }
    DOCUMENTS {
        text doc_id PK "also the ChromaDB collection name"
        text user_id FK "ON DELETE CASCADE, indexed"
        text filename
        text file_path
        int chunk_count
        int char_count
        timestamptz created_at
    }
    CHAT_HISTORY {
        text id PK
        text doc_id FK "ON DELETE CASCADE, indexed"
        text question
        text answer
        int chunks_used
        timestamptz created_at
    }
```

- Foreign keys cascade: deleting a user removes their documents, deleting a document removes its chat history.
- The database module removes URL parameters `asyncpg` cannot use (such as Neon's `channel_binding`), retries a few times when a serverless database is waking up, and keeps a small connection pool.
- Not in Postgres: the PDF files, profile pictures and the search index live on the data volume.

---

## Key flows

### Upload and indexing

```mermaid
sequenceDiagram
    actor U as User
    participant FE as React SPA
    participant API as FastAPI (doc.py)
    participant FS as Data volume
    participant CH as ChromaDB
    participant PG as PostgreSQL

    U->>FE: Select PDF
    FE->>API: POST /api/doc/upload (Bearer JWT, multipart)
    API->>API: get_user_id + upload rate limit
    API->>FS: Save file
    API->>API: PyMuPDF extracts text per page
    API->>API: Sentence-aware chunks (max 1200 chars, no page crossing)
    API->>CH: embed_store (collection = doc_id)
    API->>PG: INSERT documents row
    API-->>FE: doc_id, chunk count
```

A failed upload removes everything it created (file and collection), so no orphans remain. Embedding happens once, at upload time.

### Question answering

```mermaid
sequenceDiagram
    participant FE as React SPA
    participant API as FastAPI (chat.py)
    participant PL as pipeline.py
    participant CH as ChromaDB
    participant LLM as Claude
    participant PG as PostgreSQL

    FE->>API: POST /api/chat/ask (doc_id + question)
    API->>PG: Ownership check
    API->>PL: answer_question
    PL->>PL: Input guard, answer cache
    PL->>CH: Hybrid retrieval (exact)
    PL->>PL: Relevance gate, router
    PL->>LLM: Excerpts + question (+ tools for hard questions)
    LLM-->>PL: Tool calls, then submit_answer
    PL->>PL: Output guard, cascade if unsure
    PL-->>API: answer, sources, usage
    API->>PG: INSERT chat_history
    API->>API: One JSON log line
    API-->>FE: answer, sources, route, model, cost
```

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
    G-->>API: Profile (google_id, email, name, picture)
    API->>PG: Match by google_id or email, link or create
    API-->>U: 302 to FRONTEND_URL/app?token=JWT
```

A picture you uploaded yourself is kept; Google's picture is only used while you have none.

---

## API overview

**Auth** (`routes/auth.py`)
| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/api/auth/register` | No | Create an account, returns a JWT |
| POST | `/api/auth/login` | No | Log in, returns a JWT |
| GET | `/api/auth/google` | No | Redirects to Google's consent screen |
| GET | `/api/auth/google/callback` | No | Handles the callback, redirects to `FRONTEND_URL` with `?token=` |
| GET | `/api/auth/me` | Yes | Current user's profile |
| PATCH | `/api/auth/me` | Yes | Change your name (trimmed, 2 to 100 characters) |
| POST | `/api/auth/me/avatar` | Yes | Upload a profile picture (PNG, JPEG or WebP, up to 2 MB) |
| DELETE | `/api/auth/me/avatar` | Yes | Remove the profile picture |
| GET | `/api/auth/avatar/{user_id}` | No | Serve a picture (the id must be a UUID; used by `<img>` tags) |

**Documents** (`routes/doc.py`)
| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/api/doc/upload` | Yes | Upload a PDF, index it, returns `doc_id` |
| GET | `/api/doc/` | Yes | List the current user's documents |
| DELETE | `/api/doc/{doc_id}` | Yes | Delete a document, its vectors and its cached answers |

**Chat** (`routes/chat.py`)
| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/api/chat/ask` | Yes | Ask a question. Returns `answer`, `sources`, `route`, `model`, `cached`, `blocked`, `steps`, `tools_used`, `usage` |
| GET | `/api/chat/history/{doc_id}` | Yes | Chat history for a document |
| DELETE | `/api/chat/history/{doc_id}` | Yes | Clear chat history for a document |

**Health:** `GET /api/health` is a liveness check. Authenticated routes expect `Authorization: Bearer <token>`.

**Status codes for AI problems:** 429 (busy, with `Retry-After`), 503 (unavailable), 504 (timeout), 502 (AI service not available), 500 (our own bug). Each carries a short `ref` that matches one log line.

---

## Configuration

Everything is read from environment variables (or `.env`). The ones you will touch:

| Variable | Purpose |
|---|---|
| `ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL` | Claude access; the base URL is only for a proxy or reseller |
| `LLM_MODEL`, `SMALL_MODEL` | Strong and small model names |
| `DATABASE_URL` | Postgres connection string (with Supabase, use the Session pooler string) |
| `SECRET_KEY` | JWT signing key |
| `FRONTEND_URL` | CORS origin and where Google login returns to |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URL` | Google OAuth |
| `UPLOAD_FOLDER`, `CHROMA_DIR`, `AVATAR_FOLDER` | Where files and the index are stored (point all three at a persistent volume in production) |
| `PIECE_SIZE`, `TOP_K_RES`, `NEIGHBORS`, `HYBRID_SEARCH`, `RELEVANCE_MAX_DISTANCE` | Chunking and retrieval. Changing `PIECE_SIZE` means recalibrating `RELEVANCE_MAX_DISTANCE` with the evals |
| `RATE_ASK_PER_MIN`, `RATE_ASK_PER_DAY`, `RATE_UPLOAD_PER_HOUR`, `RATE_PROFILE_PER_HOUR` | Per-user limits (`0` turns one off) |
| `ROUTING`, `CASCADE`, `PROMPT_CACHE`, `ANSWER_CACHE_TTL` | Cost switches |

`.env.example` lists the variables needed on a server.

---

## Run it locally

```bash
# Backend (from Backend/)
pip install -r requirements.txt
python -m uvicorn app:app --reload

# Frontend (from Frontend/)
npm install
npm run dev            # http://localhost:5173, proxies /api to localhost:8000
```

---

## Testing and evaluation

```bash
python -m pytest tests -q          # from Backend/: offline, no API key, no network
python -m evals.smoke               # live smoke test with the real API, costs a few cents
python -m evals.check_stability evals/dataset.json --chunk-size 800 --builds 4
npm run lint && npm run build       # from Frontend/
```

- **Offline tests** cover auth, chunking, the pipeline (with a scripted fake Anthropic client), the agent's step limit, retrieval, routing, rate limits, the profile endpoints, Claude error mapping, the MCP server's input handling and the database URL cleaning.
- **Evals** (`evals/`) measure retrieval and answer quality on a dataset. `check_stability` proves retrieval is repeatable before small differences between settings are trusted.
- Generated eval questions are easier than real ones: review the draft dataset and add hard questions of your own.

---

## Deployment

The recommended setup, and what it costs to run:

| Part | Where |
|---|---|
| Frontend | Vercel (root directory `Frontend`, build `npm run build`, output `dist`) |
| Backend | A small VPS (2 vCPU / 4 GB is enough) running `docker-compose.vps.yml`: the backend and Caddy |
| Database | Supabase Postgres |

```mermaid
flowchart TB
    Internet --> VC["Vercel: static SPA"]
    VC -->|"/api/* rewrite (vercel.json)"| CD
    subgraph VPS["Small VPS (Docker Compose)"]
        CD["Caddy<br/>80/443, automatic HTTPS"]
        API["backend container<br/>FastAPI + embedding model"]
        VOL[("named volume: /data<br/>uploads, vectorstore, avatars")]
    end
    CD --> API
    API --- VOL
    API --> SB[("Supabase Postgres")]
    API --> Claude["Claude API"]
    API --> Google["Google OAuth"]
```

Steps in short:
1. Push the repository to GitHub. `.env`, `uploads/`, `vectorstore/` and `avatars/` must be git-ignored.
2. On the server: install Docker, clone the repo, copy `.env.example` to `.env`, fill it in, then `docker compose -f docker-compose.vps.yml up -d --build`.
3. Point a hostname (for example a free DuckDNS name) at the server; Caddy obtains the HTTPS certificate by itself.
4. Put that hostname in `Frontend/vercel.json` (the `/api` rewrite) and deploy the frontend on Vercel.
5. Set `FRONTEND_URL` and `GOOGLE_REDIRECT_URL` to the Vercel address and add them in Google Cloud Console.
6. Update later with `git pull` and `docker compose -f docker-compose.vps.yml up -d --build`.

Notes:
- The image runs as a non-root user. `entrypoint.sh` starts as root only to fix the ownership of the mounted data volume, then drops privileges.
- Folder names under `src/` are lowercase (`components`, `sections`) and every import must match exactly: Linux is case-sensitive even though Windows is not.
- Backend state lives in the data volume and in Postgres. **Back up the volume**; there are no automatic backups.

---

## Working with Claude Code and MCP

- [`CLAUDE.md`](CLAUDE.md) gives Claude Code the commands, the rules that are easy to break (prompt-cache prefix, exact retrieval, single worker, never log user text) and the definition of done.
- `.claude/settings.json` allows tests, lint, build and read-only git, and denies reading `.env` and uploads, destructive deletes and pushes. `/run-checks` and `/review-prompt-change` are reusable slash commands.
- `Backend/mcp_server.py` exposes `list_documents`, `search_document` and `get_page`; `.mcp.json` registers it. It has **no login**, so it is for use on your own machine only.

---

## Security notes

- Passwords are hashed with Argon2, rehashed on login if the stored parameters are outdated.
- JWTs are signed with HS256 and expire after 7 days by default (`JWT_EXP_MIN`).
- Every document and chat route checks `documents.user_id`; a document that is not yours returns the same 404 as one that does not exist.
- **Prompt injection:** retrieved text and tool results are treated as data, never instructions. A regex input guard blocks obvious attacks before any cost, and the output guard refuses answers that quote internal instructions or tool names.
- **Citations are verified:** a page the model was never shown is removed or rejected.
- **Rate limits** per user on questions, uploads and profile changes; a rejected request uses up none of the windows.
- **Pictures are judged by their bytes**, not by the file name or the browser's content type; the serving route accepts only a UUID, so nothing else reaches the file system.
- **No leaks:** raw exception text never reaches a client, and log lines never contain questions, answers or document text.
- Secrets live in `.env` on the server only and are never committed.
- Google accounts are matched by `google_id` first, then by email, and linked on first login.

---

## Known gaps

- **Single worker only.** The rate limiter, the answer cache and the search index live in process memory. Scaling to several workers needs Redis for the first two and care with Chroma's local storage.
- **The `/api` rewrite goes through Vercel**, which has documented time limits for proxied requests. Very slow answers or very large uploads may need the browser to call the backend directly (then CORS must be set from `FRONTEND_URL`).
- **No refresh-token flow.** The JWT has a fixed 7-day life; after that the user is logged out on their next action.
- **No automatic backups** of the data volume.
- **No streaming.** Answers arrive whole.
- **Profile pictures are public by unguessable id.** Anyone who has a user's UUID can fetch that picture.
- **The MCP server has no authentication** and reads every document in the local store.
- **Routing is wording-based** (a regex plus length), not learned from traffic.
- **Chroma collections are not garbage-collected** if a `documents` row is removed outside the API.
- **No migration tool.** The schema is created on startup; changing a column needs a manual step.
- **Marketing content is illustrative:** the pricing limits are not enforced by the backend, and the testimonials are samples. The contact form opens the visitor's email app rather than sending mail.
- **Scanned PDFs are rejected** (no OCR).

---

## Roadmap

- [x] OAuth redirect target configurable via `FRONTEND_URL`
- [x] Automated tests (backend, offline)
- [x] Rate limiting per user
- [x] Cited answers, guardrails, model routing, prompt and answer caching
- [x] Profile page with name and picture
- [x] Redesign: black and white, new fonts and icons, one stylesheet per component
- [x] Structured logging and proper error codes for Claude failures
- [x] MCP server and Claude Code project configuration
- [ ] Refresh tokens and silent re-authentication
- [ ] Multi-document chat (ask across more than one file)
- [ ] Stream answers instead of waiting for the whole generation
- [ ] Redis for the limiter and cache, so more than one worker can run
- [ ] Automatic backups of the data volume
- [ ] OCR for scanned PDFs
- [ ] Per-user storage quotas that match the pricing page
