# DocuMind – Project Status

_Snapshot: 2026-11-08. Built from the git working tree, not from running the app, so "done" means "code exists", not "verified"._

## What the project is
A RAG chatbot: users sign up, upload PDFs, and ask questions answered from their own documents.
- **Backend:** FastAPI, Postgres (asyncpg), ChromaDB + sentence-transformers, Anthropic Claude.
- **Frontend:** React + Vite (deployed with `vercel.json`).
- **Deploy:** `docker-compose.yml`, `docker-compose.prod.yml`, `Backend/Dockerfile`.

## Where we are

### Committed (last commit `d4b03a5`)
- Auth bug fixes.
- User-scoped doc and chat access.
- Rebrand to DocuMind; logo and mock stats removed.

### Uncommitted work (large, none of it committed)
**Backend**
- Moved from Gemini to Anthropic. `config.py` now has `ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL`, `LLM_MODEL`, `SMALL_MODEL`, `JUDGE_MODEL`, `LLM_EFFORT`, `MAX_ANSWER_TOKENS`.
- New answer pipeline in `utils/pipeline.py`:
  input guard → answer cache → retrieve → router → agent (LLM + tools) → output guard → cascade to the strong model if unsure.
- New modules: `agent.py`, `guardrails.py`, `router.py`, `pipeline.py`.
- Retrieval rewritten in `vectorStore.py`: hybrid search (BM25 + vector), MMR, `FETCH_K`, `MAX_DISTANCE`, optional rerank (off by default).
- `pdfParser.py` rewritten.
- Cost controls: routing, cascade, prompt caching, answer cache (TTL 3600 s, 512 entries).
- Evals in `Backend/evals/` (`dataset.json`, `baseline.json`, `run_evals.py`, `smoke.py`, `make_dataset.py`, sample PDF).
- Tests in `Backend/tests/test_pipeline.py`.
- `requirements.txt` gains `anthropic` and `rank-bm25`.

**Frontend**
- Reworked `ChatWindow`, `ChatPage`, `api/index.js`, `Hero`, `Feature`, `Navbar`, `Footer`, `HomePage`, `LoginPage`, `SignupPage`, `MessageBubble`, `index.html`.

**Housekeeping**
- Many `Backend/vectorstore/<uuid>/*.bin` files show as deleted. `Backend/vectorstore/` and `Backend/uploads/` are now in `.gitignore`, but these files were previously tracked.

## What to check before moving on
1. **Run the tests:** `cd Backend && pytest tests/` (use the `rag_env` venv).
2. **Install dependencies cleanly** from `requirements.txt` in a fresh venv. Confirm `anthropic` and `rank-bm25` install and import.
3. **Model IDs:** `config.py` defaults to `claude-sonnet-5-5` and `claude-haiku-5-5`. Confirm they work with your key, and with `ANTHROPIC_BASE_URL` if you use a proxy.
4. **Env vars:** `.env` must contain `ANTHROPIC_API_KEY`, `SECRET_KEY` and `DATABASE_URL`. The old `GEMINI_API_KEY` is no longer read. Also update the compose files and the prod environment (Render, Vercel or wherever you deploy).
5. **Run the evals:** `python evals/run_evals.py`, then compare with `evals/baseline.json`. Check that hybrid search really beats vector-only, as the comment in `config.py` claims.
6. **Smoke test end to end:** `python evals/smoke.py`, then sign up, upload a PDF, ask a question, and check the sources. Also try an off-topic question and a prompt-injection attempt to exercise the guardrails.
7. **Frontend:** `npm run dev` and `npm run lint`. Check that the chat page matches the new `api/index.js` and the response fields (`route`, `model`, `sources`).
8. **Existing vectors:** old Chroma collections were built with the old chunking and parser. Re-ingest existing documents, or confirm they still query correctly.
9. **Auth and scoping:** confirm one user cannot read another user's docs or chats.
10. **Line endings:** git warns that LF will become CRLF. Consider adding a `.gitattributes`.

## Left to do
- [ ] Review and commit the uncommitted work in logical chunks (backend LLM and pipeline, retrieval, evals and tests, frontend). Also commit the removal of the tracked vectorstore binaries, using `git rm --cached` if the files are still tracked.
- [ ] `Backend/routes/payments.py` is empty and not registered in `app.py`. Decide whether to implement it or delete it.
- [ ] Add tests for auth, doc upload and chat routes. Only the pipeline is tested so far.
- [ ] Decide on `RERANK` (currently off) and `MIN_RERANK` using the eval results.
- [ ] Production readiness:
  - Check the CORS origins.
  - Add rate limiting, upload size and type limits, and a cleanup policy for `uploads/` and `vectorstore/`.
  - Use persistent volumes for the vectorstore in Docker.
  - Add logging and cost/usage tracking, since `Usage` is already collected.
- [ ] Update the frontend `README.md` and add a root README covering setup, env vars, and how to run the evals.
- [ ] Deploy and verify (Docker prod compose and Vercel).
