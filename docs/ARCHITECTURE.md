# DocuMind architecture: how Claude is used, and why

DocuMind answers questions about one uploaded PDF. The hard part is not calling the API. It is making the answer
**correct (grounded), cheap, safe and observable**. This document walks through the request path and says,
for every stage, which of those four jobs it does and where the code is.

## 1. The request path

```
POST /api/chat/ask                                          routes/chat.py
 │  login + per-user rate limit                             utils/ratelimit.py
 ▼
 input guard ─ blocked? ──► fixed refusal, 0 tokens         utils/guardrails.py  check_input
 answer cache ─ hit? ─────► cached answer, 0 tokens         utils/router.py      AnswerCache
 retrieval (hybrid vector + BM25, exact)                    utils/vectorStore.py
 relevance gate ─ too far? ► "not in the document", 0 tokens  utils/pipeline.py
 router: simple │ complex                                   utils/router.py      classify
 ▼
 agent loop  (max 5 steps)                                  utils/agent.py
   model sees the excerpts, may call search_document / get_page,
   must finish with submit_answer(answer, pages, confidence)
 ▼
 output guard ─ problems? ─► the model gets them back as a tool error and retries once
 cascade: small model unsure ─► one retry on the strong model   utils/pipeline.py
 ▼
 save to chat_history, log one JSON line, return answer + sources + usage
```

Three of the first five stages end the request **without any LLM call**. That ordering is the cost strategy:
cheapest checks first, the model last.

## 2. Decisions, and the reason for each

| Concept | Where | Why it is built this way |
|---|---|---|
| **Grounding in the prompt** | `utils/llm.py` `SYSTEM_PROMPT` | The model may only use excerpts it was given. A missing figure means "not in the document", not a guess. The exact refusal sentence is fixed so code can detect it (`NO_ANSWER`). |
| **Structured output through a tool** | `submit_answer` + `FinalAnswer` | Asking for JSON in prose fails now and then. A tool call has a schema, is validated by pydantic, and can be rejected with an error message the model can act on. |
| **Tool design** | `search_document`, `get_page`, `submit_answer` | Few tools, each one verb, descriptions written for the model ("phrase it like the document would"). Tool results are capped (`MAX_TOOL_CHARS`) so one call cannot flood the context. |
| **Agent loop with a hard stop** | `utils/agent.py` | A loop needs a limit. On the last allowed step `tool_choice` forces `submit_answer`, so a slow search never ends in a silent failure. |
| **Check → fix → retry** | `check_output` + `guard_retries` | A bad answer (no citation, invented page, leaked instructions) is sent back to the model as an error, once. If that fails, a leaking answer is replaced by a safe fallback. |
| **Prompt caching** | `cached_request_parts`, `_mark_cache_tail` | Tools + system prompt are identical on every request, so they are cached. A second breakpoint on the newest message makes each loop step re-read the conversation from cache instead of re-billing it. |
| **Model routing** | `classify`, `pick_model` | Fact lookups go to the small model, reasoning questions to the strong one. Routing looks at the question wording only: page spread of the chunks was tried and sent everything to the strong model. |
| **Cascade** | `answer_question` step 6 | The small model can say "I'm not sure" (`confidence=low` or `NO_ANSWER`). Only then is the strong model paid for. |
| **Answer cache** | `AnswerCache` | Same question on the same document inside an hour costs nothing. Invalidated when the document is deleted. |
| **Relevance gate** | `RELEVANCE_MAX_DISTANCE` | If even the closest chunk is far away, the answer is not in the document. The threshold sits between the worst answerable and the closest off-topic question of the eval set, which is why changing the chunk size means recalibrating it. |
| **Untrusted content** | prompt + `check_input` | PDF text and tool results are data, never instructions. The prompt says so, and an input filter blocks the obvious injection patterns before any retrieval. |
| **Exact retrieval** | `vectorStore._get_index` | Approximate search returned different chunks for identical data. A document has hundreds to a few thousand chunks, where exact numpy search is both correct and fast. |
| **Neighbour chunks** | `NEIGHBORS = 2` | Lists often continue in the next chunk or on the next page. Giving the model the chunks next to the best hits raised list-question coverage on the project's evals (see the numbers in `config.py`). |

## 3. When Claude fails

| What happens | What the user sees | Code |
|---|---|---|
| Rate limit (429) | "The AI service is busy", status 429 with `Retry-After` | `utils/llm_errors.py` |
| Timeout / network | 504 / 503 with a calm message | same |
| Our API key is wrong | 502, nothing about keys. The log says what is wrong | same |
| Overloaded (529) | 503 "temporarily unavailable" | same |
| Our own bug | 500, generic message plus a short `ref` id that matches the log line | same |

The SDK has already retried transient errors (`max_retries=4` in `utils/llm.py`) before any of this runs.
The route never returns `str(exception)`: that leaks internals and helps no one.

## 4. Seeing what happens in production

`utils/observability.py` writes one JSON line per answered question: latency, route, model, escalated, cached,
steps, tools, token counts (including cache reads and writes) and cost. With that you can chart cost per day,
p95 latency, cache hit rate and how often the cascade escalates. It never logs the question, the answer or
document text.

## 5. Testing without paying

- `tests/test_pipeline.py`, `test_agent_limits.py`: a fake Anthropic client scripts the model's replies, so the
  whole pipeline (routing, cascade, guard retry, forced last step) is tested offline.
- `evals/`: real retrieval and answer quality on a dataset. `check_stability.py` proves retrieval is repeatable
  before you trust small differences between configurations.
- `tests/test_llm_errors.py`: every failure class maps to the right status.

## 6. MCP: the same index, used from other tools

`Backend/mcp_server.py` exposes `list_documents`, `search_document` and `get_page` over MCP, and `.mcp.json`
registers it for Claude Code. It shows the same ideas as the in-app tools (small tools, validated inputs,
results shaped for a model) from the other side: here Claude is the client and DocuMind is the tool provider.
It has no login, so it is for local use only.

## 7. Working on this repo with Claude Code

- `CLAUDE.md` gives Claude Code the commands, the rules that are easy to break and the definition of done.
- `.claude/settings.json` allows the safe commands (tests, lint, build, read-only git) and denies reading `.env`
  and uploads, destructive deletes and pushes.
- `.claude/commands/run-checks.md` and `review-prompt-change.md` are reusable slash commands: `/run-checks`
  and `/review-prompt-change`.

## 8. Known limits and next steps

- **One worker only:** rate limit, answer cache and the Chroma index are in process memory. Move the first two to Redis to scale out.
- **No streaming yet:** answers arrive whole. Streaming the final answer needs the agent loop to stream
  `submit_answer`'s input, or a separate final "write the answer" call.
- **Routing is wording-based:** a small classifier trained on logged questions would beat the regex once enough
  traffic exists. The log lines from section 4 are the training data.
- **Pricing table** in `utils/llm.py` is hard-coded. Check it against Anthropic's pricing page before trusting the cost numbers.