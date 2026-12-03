"""Offline tests for the last-step rule and the relevance gate. No API key, no network."""
import asyncio
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import settings                          # noqa: E402
from utils import agent as agent_mod, pipeline       # noqa: E402
from utils.router import answer_cache                # noqa: E402
from utils.guardrails import NO_ANSWER, NO_CONTEXT   # noqa: E402

CH = [{"text": "Earthquakes are sudden shaking of the ground.", "page": 3, "chunk_idx": 0, "distance": 0.2},
      {"text": "Floods occur when water overflows.", "page": 4, "chunk_idx": 1, "distance": 0.3}]


def _tool(name, inp, id="t"):
    b = types.SimpleNamespace(type="tool_use", id=id, name=name, input=inp)
    b.model_dump = lambda exclude_none=True: {"type": "tool_use", "id": id, "name": name, "input": inp}
    return b


class FakeClient:
    def __init__(self, scripts):
        self.scripts, self.calls = scripts, []
        self.messages = self

    async def create(self, **kw):
        self.calls.append(kw)
        content = self.scripts[kw["model"]].pop(0)
        usage = types.SimpleNamespace(input_tokens=10, output_tokens=5,
                                      cache_read_input_tokens=0, cache_creation_input_tokens=0)
        return types.SimpleNamespace(content=content, usage=usage, stop_reason="tool_use")


def _go(client, q="Compare floods and earthquakes", chunks=CH):
    agent_mod.get_client = lambda: client
    answer_cache._d.clear()
    return asyncio.run(pipeline.answer_question(q, doc_id="d", retrieve=lambda q, k=None: chunks,
                                                get_page=lambda n: [CH[0]], use_cache=False))


def _searches(n):
    return [[_tool("search_document", {"query": f"q{i}"}, f"s{i}")] for i in range(n)]


def test_last_step_forces_submit_answer():
    steps = settings.AGENT_MAX_STEPS
    good = _tool("submit_answer", {"answer": "Floods occur when water overflows (p. 4).", "pages": [4], "confidence": "high"}, "z")
    c = FakeClient({settings.LLM_MODEL: _searches(steps - 1) + [[good]]})
    r = _go(c)
    assert r.steps == steps and "(p. 4)" in r.answer
    forced = [kw.get("tool_choice") for kw in c.calls]
    assert forced[-1] == {"type": "tool", "name": "submit_answer"}
    assert all(f is None for f in forced[:-1])             # earlier steps stay free


def test_answer_rejected_on_the_last_step_is_delivered_not_dropped():
    steps = settings.AGENT_MAX_STEPS
    no_cite = _tool("submit_answer", {"answer": "Floods overflow water.", "pages": [], "confidence": "medium"}, "z")
    c = FakeClient({settings.LLM_MODEL: _searches(steps - 1) + [[no_cite]]})
    r = _go(c)
    assert r.answer == "Floods overflow water." and r.answer != NO_ANSWER


def test_normal_answers_never_force_a_tool():
    good = _tool("submit_answer", {"answer": "Ground shaking (p. 3).", "pages": [3], "confidence": "high"})
    c = FakeClient({settings.SMALL_MODEL: [[good]]})
    r = _go(c, q="What is an earthquake?")
    assert r.answer == "Ground shaking (p. 3)." and "tool_choice" not in c.calls[0]


def test_gate_default_sits_inside_the_calibrated_window():
    # calibrated on the 1200-char eval: worst answerable question 0.661, closest off-topic question 0.812
    assert settings.RELEVANCE_MAX_DISTANCE is None or 0.661 < settings.RELEVANCE_MAX_DISTANCE < 0.812


def test_gate_blocks_far_chunks_without_calling_the_llm(monkeypatch):
    monkeypatch.setattr(settings, "RELEVANCE_MAX_DISTANCE", 0.5)
    far = [dict(c, distance=0.9) for c in CH]
    c = FakeClient({})
    r = _go(c, q="Who won the football world cup?", chunks=far)
    assert r.answer == NO_CONTEXT and r.route == "none" and c.calls == []


def test_gate_lets_close_chunks_through(monkeypatch):
    monkeypatch.setattr(settings, "RELEVANCE_MAX_DISTANCE", 0.5)
    good = _tool("submit_answer", {"answer": "Ground shaking (p. 3).", "pages": [3], "confidence": "high"})
    c = FakeClient({settings.SMALL_MODEL: [[good]]})
    r = _go(c, q="What is an earthquake?")
    assert r.answer == "Ground shaking (p. 3)." and len(c.calls) == 1


def test_gate_uses_the_closest_chunk_not_the_average(monkeypatch):
    monkeypatch.setattr(settings, "RELEVANCE_MAX_DISTANCE", 0.5)
    mixed = [dict(CH[0], distance=0.9), dict(CH[1], distance=0.4)]
    good = _tool("submit_answer", {"answer": "Floods (p. 4).", "pages": [4], "confidence": "high"})
    c = FakeClient({settings.SMALL_MODEL: [[good]]})
    assert _go(c, q="What is a flood?", chunks=mixed).answer == "Floods (p. 4)."