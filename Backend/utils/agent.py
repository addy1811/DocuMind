"""
Step 5 - tools + agent loop:   plan -> act -> check -> repeat.

The model sees the retrieved excerpts first (RAG, step 1). It may then call
  search_document(query)  - another semantic search, for a part of the question the excerpts miss
  get_page(page)          - read one whole page
and must finish with submit_answer(...). That call is our "check" point: the answer goes
through the output guardrails and, if it fails, the model gets the problems back as a tool
error and tries again (once) before anything reaches the user.
"""
import asyncio
from dataclasses import dataclass, field

from pydantic import ValidationError

from config import settings
from utils.guardrails import FinalAnswer, NO_ANSWER, check_output, safe_fallback
from utils.llm import (
    get_client, _extra, cached_request_parts, build_user_message,
    TOOLS, SUBMIT_ONLY, Usage,
)

MAX_TOOL_CHARS = 6000


@dataclass
class AgentResult:
    final: FinalAnswer
    seen: list[dict]              # every chunk the model was shown (initial + tool results)
    steps: int
    usage: Usage
    tools_used: list[str] = field(default_factory=list)
    guard_retries: int = 0


def _fmt_chunks(chunks: list[dict]) -> str:
    if not chunks:
        return "No matching excerpts found."
    text = "\n\n---\n\n".join(f"[page {c['page']}]\n{c['text']}" for c in chunks)
    return text[:MAX_TOOL_CHARS]


def _mark_cache_tail(messages: list[dict]) -> None:
    """Keep exactly one cache breakpoint on the newest message, so each loop step
    re-reads the growing conversation from cache instead of re-billing it."""
    for m in messages:
        if isinstance(m["content"], list):
            for b in m["content"]:
                b.pop("cache_control", None)
    last = messages[-1]["content"]
    if isinstance(last, list) and last and settings.PROMPT_CACHE:
        last[-1]["cache_control"] = {"type": "ephemeral"}


async def run_agent(question: str, chunks: list[dict], *, model: str, retrieve, get_page,
                    allow_tools: bool, max_steps: int | None = None) -> AgentResult:
    """retrieve(query) -> list[chunk];  get_page(n) -> list[chunk]   (both sync, run in a thread)."""
    max_steps = max_steps or settings.AGENT_MAX_STEPS
    system, tools = cached_request_parts(TOOLS if allow_tools else SUBMIT_ONLY)
    messages = [{"role": "user", "content": [{"type": "text", "text": build_user_message(question, chunks)}]}]

    seen: dict[tuple, dict] = {(c["page"], c["chunk_idx"]): c for c in chunks}
    allowed_pages = {c["page"] for c in chunks}
    usage, tools_used = Usage(), []
    guard_retries_left = 1 if settings.GUARD_OUTPUT else 0
    guard_retries = 0
    final: FinalAnswer | None = None
    step = 0

    while final is None and step < max_steps:
        step += 1
        _mark_cache_tail(messages)
        # last allowed step: the model MUST call submit_answer, so a slow search loop
        # never ends in a silent "could not find an answer"
        force = {"tool_choice": {"type": "tool", "name": "submit_answer"}} if step == max_steps else {}
        resp = await get_client().messages.create(
            model=model, max_tokens=settings.MAX_ANSWER_TOKENS,
            system=system, tools=tools, messages=messages, **force, **_extra(),
        )
        usage.add(model, resp.usage)
        messages.append({"role": "assistant", "content": [b.model_dump(exclude_none=True) for b in resp.content]})

        calls = [b for b in resp.content if b.type == "tool_use"]
        if not calls:
            # model answered in plain text instead of calling submit_answer: still validate it
            text = "".join(b.text for b in resp.content if b.type == "text").strip()
            cand = FinalAnswer(answer=text or NO_ANSWER, confidence="medium")
            cand, problems = check_output(cand, allowed_pages) if settings.GUARD_OUTPUT else (cand, [])
            final = safe_fallback(cand, problems)
            break

        results = []
        for call in calls:
            tools_used.append(call.name)
            out, is_err = "", False
            try:
                if call.name == "search_document":
                    found = await asyncio.to_thread(retrieve, str(call.input.get("query", "")))
                    for c in found:
                        seen[(c["page"], c["chunk_idx"])] = c
                        allowed_pages.add(c["page"])
                    out = _fmt_chunks(found)

                elif call.name == "get_page":
                    page = int(call.input.get("page", 0))
                    found = await asyncio.to_thread(get_page, page)
                    for c in found:
                        seen[(c["page"], c["chunk_idx"])] = c
                    if found:
                        allowed_pages.add(page)
                    out = _fmt_chunks(found) if found else f"Page {page} does not exist or has no text."

                elif call.name == "submit_answer":
                    cand = FinalAnswer(**call.input)
                    problems = []
                    if settings.GUARD_OUTPUT:
                        cand, problems = check_output(cand, allowed_pages)
                    if problems and guard_retries_left > 0 and step < max_steps:   # no steps left to retry: deliver it
                        guard_retries_left -= 1
                        guard_retries += 1
                        out, is_err = "Rejected, fix and call submit_answer again:\n- " + "\n- ".join(problems), True
                    else:
                        final = safe_fallback(cand, problems)
                        out = "Answer delivered."
                else:
                    out, is_err = f"Unknown tool {call.name}", True
            except (ValidationError, ValueError, TypeError) as e:
                out, is_err = f"Invalid tool input: {e}", True

            results.append({"type": "tool_result", "tool_use_id": call.id, "content": out, "is_error": is_err})

        if final is None and step == max_steps - 1:
            results.append({"type": "text", "text": "Step limit almost reached: call submit_answer now with the best answer you can support."})
        messages.append({"role": "user", "content": results})

    if final is None:   # loop ran out of steps without a valid answer
        final = FinalAnswer(answer=NO_ANSWER, confidence="low")

    return AgentResult(final=final, seen=list(seen.values()), steps=step, usage=usage,
                       tools_used=tools_used, guard_retries=guard_retries)