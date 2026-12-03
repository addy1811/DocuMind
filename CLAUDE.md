# DocuMind

Chat with a PDF. FastAPI backend (Backend/), React + Vite frontend (Frontend/). Claude answers only from the
uploaded document and cites the page for every fact. Read `docs/ARCHITECTURE.md` before changing anything in
`Backend/utils/`.

## Commands
- Backend (from `Backend/`): `python -m uvicorn app:app --reload`
- Backend tests, offline, no API key: `python -m pytest tests -q`
- Live smoke test, costs a few cents: `python -m evals.smoke`
- Is retrieval repeatable: `python -m evals.check_stability evals/dataset.json --chunk-size 800 --builds 4`
- Frontend (from `Frontend/`): `npm run dev`, `npm run lint`, `npm run build`
- MCP server for local use: `python Backend/mcp_server.py` (registered in `.mcp.json`)

## How a question is answered (`Backend/utils/pipeline.py`)
input guard -> answer cache -> retrieval -> relevance gate -> router -> agent loop (tools) -> output guard -> cascade.
Every stage exists to avoid an LLM call, or to make the call cheaper or safer. Do not add a stage without saying
which of those three it does.

## Rules that are easy to break
- **Prompt cache:** the cached prefix is the tool schemas plus `SYSTEM_PROMPT` in `utils/llm.py`. Never put a
  timestamp, id, user name or per-document text in either. One changed byte re-bills the whole prefix.
- **Retrieval is exact (numpy), on purpose.** Chroma's approximate query() was measured returning different
  results for identical data. Chroma only stores; it does not rank. Do not switch back to `collection.query()`.
- **Changing `PIECE_SIZE` means recalibrating `RELEVANCE_MAX_DISTANCE`.** Re-run the evals and read the
  "gate calibration" table before touching either (see the comments in `config.py`).
- **Single worker only.** The rate limiter, the answer cache and the Chroma index live in process memory.
  Several workers need Redis for the first two.
- **Never log user text.** Log ids, counts, tokens, cost and latency (`utils/observability.py`), never the
  question, the answer or document content.
- **Claude errors go through `utils/llm_errors.py`.** Routes must not return `str(exception)` to the client.
- **Avatars are judged by their bytes** (`utils/images.py`), never by file name or Content-Type.
- Secrets live in `.env` only. Never print or commit it.

## Conventions
- Python: type hints, small functions, a docstring that says WHY, not what.
- Every behaviour change in the pipeline gets an offline test in `Backend/tests/` using the fake Anthropic client
  pattern from `tests/test_pipeline.py`. No test may need a network or an API key.
- Frontend: one stylesheet per component, in a `styles/` folder next to it. Folder names are lowercase
  (`components/`, `sections/`) and every import must match the spelling exactly (the deploy runs on Linux).
- Colours and fonts come from the variables in `src/index.css`. Do not hard-code hex values in components.

## Before you say a task is done
1. `python -m pytest tests -q` passes.
2. `npm run lint` and `npm run build` pass.
3. If `SYSTEM_PROMPT`, the tools, retrieval settings or chunking changed: run `python -m evals.smoke` and the
   evals, and report the numbers before and after.