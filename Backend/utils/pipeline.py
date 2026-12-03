"""
The whole answer pipeline in one place (used by /api/chat/ask and by the evals):

  input check -> answer cache -> retrieve (RAG) -> router -> agent(LLM + tools)
              -> output check (inside the agent) -> cascade if unsure -> answer
"""
import asyncio
from dataclasses import dataclass, field

from config import settings
from utils.agent import run_agent
from utils.guardrails import check_input, BLOCKED, NO_ANSWER, NO_CONTEXT
from utils.llm import Usage
from utils.router import classify, pick_model, answer_cache


def closest_distance(chunks: list[dict]) -> float | None:
    """Distance of the chunk nearest to the question (lower = more relevant); None if unknown."""
    near = [c["nearest"] for c in chunks if c.get("nearest") is not None]
    if near:
        return min(near)
    dist = [c["distance"] for c in chunks if c.get("distance") is not None]
    return min(dist) if dist else None


@dataclass
class PipelineResult:
    answer: str
    sources: list[dict] = field(default_factory=list)
    route: str = ""                  # blocked | cache | none | simple | complex
    model: str = ""
    cached: bool = False
    blocked: bool = False
    escalated: bool = False
    steps: int = 0
    tools_used: list[str] = field(default_factory=list)
    guard_retries: int = 0
    confidence: str = ""
    usage: dict = field(default_factory=dict)


async def answer_question(question: str, *, doc_id: str, retrieve, get_page,
                          use_cache: bool = True, force_model: str | None = None) -> PipelineResult:
    """retrieve(query, top_k=None) -> chunks and get_page(n) -> chunks are sync callables."""
    # 1. input guardrail: a blocked request costs nothing
    if settings.GUARD_INPUT:
        g = check_input(question)
        if not g.allowed:
            return PipelineResult(answer=BLOCKED, route="blocked", blocked=True)
        question = g.text

    # 2. answer cache
    if use_cache and not force_model:
        hit = answer_cache.get(doc_id, question)
        if hit:
            return PipelineResult(**{**hit.__dict__, "route": "cache", "cached": True, "usage": Usage().as_dict()})

    # 3. RAG
    chunks = await asyncio.to_thread(retrieve, question, None)
    if not chunks:
        return PipelineResult(answer=NO_CONTEXT, route="none")

    # 3b. relevance gate: even the closest chunk is far from the question -> it is not in the
    #     document, so answer "not found" without paying for an LLM call (off unless configured)
    if settings.RELEVANCE_MAX_DISTANCE is not None:
        best = closest_distance(chunks)
        if best is not None and best > settings.RELEVANCE_MAX_DISTANCE:
            return PipelineResult(answer=NO_CONTEXT, route="none")

    # 4. router
    tier = classify(question, chunks)
    model = force_model or pick_model(tier)
    small = model == settings.SMALL_MODEL and model != settings.LLM_MODEL

    def _search(q: str):
        return retrieve(q, settings.TOP_K_RES)

    # 5. LLM + tools + output guardrails
    total = Usage()
    res = await run_agent(question, chunks, model=model, retrieve=_search, get_page=get_page,
                          allow_tools=not small or tier == "complex")
    total.merge(res.usage)
    escalated = False

    # 6. cascade: the small model was unsure -> one retry on the strong model
    if small and settings.CASCADE and (res.final.answer == NO_ANSWER or res.final.confidence == "low"):
        res = await run_agent(question, chunks, model=settings.LLM_MODEL, retrieve=_search,
                              get_page=get_page, allow_tools=True)
        total.merge(res.usage)
        model, escalated = settings.LLM_MODEL, True

    out = PipelineResult(
        answer=res.final.answer,
        sources=res.seen,
        route=tier,
        model=model,
        escalated=escalated,
        steps=res.steps,
        tools_used=res.tools_used,
        guard_retries=res.guard_retries,
        confidence=res.final.confidence,
        usage=total.as_dict(),
    )
    if use_cache and not force_model:
        answer_cache.put(doc_id, question, out)
    return out