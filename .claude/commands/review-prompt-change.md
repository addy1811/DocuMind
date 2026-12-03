---
description: Review a change to the system prompt, tools or retrieval settings for cost and safety
---
Review the current diff, looking only at `Backend/utils/llm.py`, `guardrails.py`, `router.py` and `config.py`.

Check, and answer each with yes / no / unsure plus one line of evidence:
1. Does anything per-request (a timestamp, id, user or document text) now sit inside `SYSTEM_PROMPT` or the tool
   schemas? That would break the prompt cache.
2. Does a new instruction conflict with an existing GROUNDING rule (the model must never answer from outside
   knowledge)?
3. Is there an offline test that fails if this change is reverted?
4. Does `PIECE_SIZE`, `TOP_K_RES`, `NEIGHBORS` or `MAX_DISTANCE` change? If so, is `RELEVANCE_MAX_DISTANCE`
   recalibrated?
5. Could any new log line contain question, answer or document text?

End with one sentence: safe to merge, or the one thing to fix first.