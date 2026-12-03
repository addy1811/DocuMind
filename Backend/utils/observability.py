"""
One structured log line per answered question: the numbers you need to run an LLM feature in production.

  latency_ms   how long the user waited (end to end)
  route/model  which tier answered (see utils/router.py) and whether the cascade escalated
  tokens/cost  input, output, cache_read, cache_write and dollars (see utils/llm.py: Usage)
  cached       served from the answer cache: no LLM call at all
  steps/tools  how many agent-loop turns and which tools it used

NEVER logged: the question text, the answer text or document content. Those are the user's data.
Ship these lines to any log tool and you can chart cost per day, p95 latency, cache hit rate and escalation rate.
"""
import json
import logging
import time
import uuid

log = logging.getLogger("documind.llm")
if not log.handlers:                                  # plain JSON lines on stdout, whatever the web server does
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(_h)
    log.setLevel(logging.INFO)
    log.propagate = False


def new_request_id() -> str:
    return uuid.uuid4().hex[:8]


def build_record(*, request_id: str, doc_id: str, user_id: str, started: float, result) -> dict:
    u = result.usage or {}
    return {
        "event": "answer",
        "request_id": request_id,
        "user": user_id[:8],
        "doc": doc_id[:8],
        "latency_ms": round((time.perf_counter() - started) * 1000),
        "route": result.route,
        "model": result.model or None,
        "cached": result.cached,
        "blocked": result.blocked,
        "escalated": result.escalated,
        "steps": result.steps,
        "tools": result.tools_used,
        "guard_retries": result.guard_retries,
        "confidence": result.confidence or None,
        "tokens_in": u.get("input_tokens", 0),
        "tokens_out": u.get("output_tokens", 0),
        "cache_read": u.get("cache_read_tokens", 0),
        "cache_write": u.get("cache_write_tokens", 0),
        "cost_usd": u.get("cost_usd", 0),
    }


def log_answer(**kw) -> None:
    log.info(json.dumps(build_record(**kw)))