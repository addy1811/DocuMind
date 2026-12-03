"""
Offline retrieval tests on a real in-memory Chroma index, with a tiny fake embedding model
(no download, no network). Covers the 'nearest chunk' distance, neighbour expansion, the
strict evidence matching / coverage in the eval, and the judge no longer scoring its own failures as 0.
"""
import asyncio
import hashlib
import importlib
import os
import re
import sys
import types
import uuid

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DIM = 64


class FakeModel:
    """Bag-of-words embedding: texts that share words are close."""
    def __init__(self, *a, **k):
        pass

    def encode(self, texts, batch_size=32, normalize_embeddings=True, **k):
        out = []
        for t in texts:
            v = np.zeros(DIM, dtype=np.float32)
            for w in re.findall(r"\w+", t.lower()):
                seed = int(hashlib.md5(w.encode()).hexdigest()[:8], 16)
                v += np.random.default_rng(seed).normal(size=DIM).astype(np.float32)
            n = np.linalg.norm(v)
            out.append(v / n if n else v)
        return np.array(out)


CHUNKS = [  # a list that starts at the end of page 2 and continues on page 3
    {"text": "Introduction to hazards and general background of the document", "chunk_idx": 0, "page": 1},
    {"text": "Earthquakes shake the ground and damage buildings in seismic zones", "chunk_idx": 1, "page": 1},
    {"text": "Floods occur when rivers overflow their banks after heavy rain", "chunk_idx": 2, "page": 2},
    {"text": "Mitigation measures include these categories structural nonstructural", "chunk_idx": 3, "page": 2},
    {"text": "warning systems environmental measures community training technological tools", "chunk_idx": 4, "page": 3},
    {"text": "Cyclones form over warm ocean water with low pressure systems", "chunk_idx": 5, "page": 3},
    {"text": "Landslides happen on steep slopes after rainfall or earthquakes", "chunk_idx": 6, "page": 4},
]


@pytest.fixture
def vs(monkeypatch):
    fake = types.ModuleType("sentence_transformers")
    fake.SentenceTransformer = FakeModel
    fake.CrossEncoder = FakeModel
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake)
    sys.modules.pop("utils.vectorStore", None)
    mod = importlib.import_module("utils.vectorStore")
    yield mod
    sys.modules.pop("utils.vectorStore", None)


@pytest.fixture
def col(vs):
    import chromadb
    name = "t" + uuid.uuid4().hex[:10]
    c = vs.create_collection(chromadb.EphemeralClient(), name)
    vs.embed_store(CHUNKS, c, name)
    return c


def _exact_nearest(vs, col, question):
    emb = np.asarray(col.get(include=["embeddings"])["embeddings"], dtype=np.float32)
    q = vs.embedding_model.encode([question], normalize_embeddings=True)[0].astype(np.float32)
    return float(1 - (emb @ q).max())


@pytest.mark.parametrize("hybrid", [True, False])
def test_every_chunk_carries_the_true_nearest_distance(vs, col, hybrid):
    q = "Cyclones form over warm ocean water"
    chunks = vs.retrieve_chunks(q, col, top_k=3, hybrid=hybrid, max_distance=2.0)
    exact = _exact_nearest(vs, col, q)
    assert chunks and all(abs(c["nearest"] - exact) < 1e-4 for c in chunks)


def test_nearest_is_small_for_on_topic_and_large_for_off_topic(vs, col):
    near = vs.retrieve_chunks("Floods occur when rivers overflow", col, top_k=3, hybrid=True)[0]["nearest"]
    far = vs.retrieve_chunks("quantum chromodynamics lagrangian", col, top_k=3, hybrid=True)[0]["nearest"]
    assert near < 0.4 < far


def test_neighbors_off_by_default(vs, col):
    chunks = vs.retrieve_chunks("Mitigation measures categories", col, top_k=2, hybrid=True)
    assert len(chunks) == 2 and not any(c.get("neighbor") for c in chunks)


def test_neighbors_bring_the_rest_of_a_list_across_a_page_break(vs, col):
    # the best hit is chunk 3 (end of page 2); the list continues in chunk 4 on page 3
    plain = vs.retrieve_chunks("Mitigation measures include these categories", col, top_k=1, hybrid=True)
    assert [c["chunk_idx"] for c in plain] == [3]
    wide = vs.retrieve_chunks("Mitigation measures include these categories", col, top_k=1, hybrid=True, neighbors=1)
    assert [c["chunk_idx"] for c in wide] == [2, 3, 4]                    # reading order
    assert [c["page"] for c in wide] == [2, 2, 3]                          # crosses the page break
    added = [c for c in wide if c.get("neighbor")]
    assert {c["chunk_idx"] for c in added} == {2, 4}
    assert all(c["distance"] is not None and c["nearest"] == plain[0]["nearest"] for c in added)


def test_neighbors_never_duplicate_a_chunk_already_retrieved(vs, col):
    chunks = vs.retrieve_chunks("Mitigation measures include these categories", col, top_k=4, hybrid=True, neighbors=1)
    idx = [c["chunk_idx"] for c in chunks]
    assert len(idx) == len(set(idx))


def test_neighbors_at_the_start_of_the_document(vs, col):
    chunks = vs.retrieve_chunks("Introduction to hazards and general background", col, top_k=1, hybrid=True, neighbors=2)
    idx = [c["chunk_idx"] for c in chunks]
    assert idx[0] == 0 and min(idx) >= 0 and len(idx) == len(set(idx))


class _NoApproximateSearch:
    """A collection whose Chroma query() blows up: proves ranking never goes through the approximate index."""
    def __init__(self, col):
        self._col = col
        self.name = col.name

    def count(self):
        return self._col.count()

    def get(self, *a, **k):
        return self._col.get(*a, **k)

    def query(self, *a, **k):
        raise AssertionError("retrieval must not use Chroma's approximate query()")


@pytest.mark.parametrize("hybrid", [True, False])
def test_ranking_never_uses_the_approximate_index(vs, col, hybrid):
    chunks = vs.retrieve_chunks("Floods occur when rivers overflow", _NoApproximateSearch(col), top_k=3,
                                hybrid=hybrid, max_distance=2.0, neighbors=1)
    assert chunks and chunks[0]["nearest"] < 0.4


def _fresh_collection(vs, chunks):
    import chromadb
    name = "t" + uuid.uuid4().hex[:10]
    c = vs.create_collection(chromadb.EphemeralClient(), name)
    vs.embed_store(chunks, c, name)
    return c


def test_same_data_gives_the_same_chunks_on_every_build(vs):
    questions = ["Floods occur when rivers overflow", "Mitigation measures categories", "steep slopes rainfall",
                 "quantum chromodynamics lagrangian"]
    seen = set()
    for _ in range(4):
        c = _fresh_collection(vs, CHUNKS)
        seen.add(tuple(tuple((x["page"], x["chunk_idx"]) for x in vs.retrieve_chunks(q, c, top_k=4, hybrid=True, doc_order=False))
                       for q in questions))
    assert len(seen) == 1


def test_identical_chunks_are_ordered_by_position_not_by_chance(vs):
    twins = [{"text": "the very same sentence about seismic zones", "chunk_idx": i, "page": 1 + i // 2} for i in range(4)]
    orders = {tuple(x["chunk_idx"] for x in vs.retrieve_chunks("seismic zones", _fresh_collection(vs, twins),
                                                               top_k=4, hybrid=True, doc_order=False)) for _ in range(4)}
    assert orders == {(0, 1, 2, 3)}


def test_new_chunks_are_searchable_after_more_are_stored(vs):
    import chromadb
    name = "t" + uuid.uuid4().hex[:10]
    c = vs.create_collection(chromadb.EphemeralClient(), name)
    vs.embed_store(CHUNKS[:3], c, name)
    assert not any("Cyclones" in x["text"] for x in vs.retrieve_chunks("Cyclones form over warm ocean water", c, top_k=7, hybrid=True))
    vs.embed_store(CHUNKS[3:], c, name)                      # adds more: the in-memory index must refresh
    assert any("Cyclones" in x["text"] for x in vs.retrieve_chunks("Cyclones form over warm ocean water", c, top_k=7, hybrid=True))


# ── eval harness ─────────────────────────────────────────────────────────────

@pytest.fixture
def ev(vs):
    sys.modules.pop("evals.run_evals", None)
    mod = importlib.import_module("evals.run_evals")
    yield mod
    sys.modules.pop("evals.run_evals", None)


CASE = {"id": "x", "pages": [13], "evidence": ["Alpha fact", "Beta fact", "Gamma fact"]}


def test_a_chunk_on_the_gold_page_without_the_fact_is_not_a_hit(ev):
    assert not ev.is_relevant({"text": "unrelated words", "page": 13}, CASE)
    assert ev.is_relevant({"text": "this has the ALPHA   fact in it", "page": 13}, CASE)
    assert not ev.is_relevant({"text": "this has the alpha fact in it", "page": 99}, CASE)     # right words, wrong page
    assert ev.is_relevant({"text": "anything", "page": 5}, {"pages": [5]})                      # no evidence: page is all we have


def test_coverage_counts_what_a_complete_answer_needs(ev):
    a = {"text": "Alpha fact", "page": 13}
    b = {"text": "Beta fact and Gamma fact", "page": 13}
    assert ev.coverage([a], CASE) == pytest.approx(1 / 3)
    assert ev.coverage([a, b], CASE) == 1.0
    assert ev.coverage([{"text": "nothing", "page": 13}], CASE) == 0.0
    assert ev.coverage([a], {"pages": [1]}) is None


def test_judge_failure_is_reported_not_scored_as_zero(ev, monkeypatch):
    async def broken(*a, **k):
        return "I cannot produce JSON right now"

    async def no_wait(*a, **k):
        return None

    monkeypatch.setattr(ev, "complete", broken)
    monkeypatch.setattr(ev.asyncio, "sleep", no_wait)
    v = asyncio.run(ev.judge("m", {"question": "q", "reference": "r"}, [], "a"))
    assert v["correctness"] is None and v["faithfulness"] is None and "judge failed" in v["reason"]


def test_judge_retries_and_recovers(ev, monkeypatch):
    replies = iter(["", 'sure: {"correctness": 5, "faithfulness": 4, "reason": "ok"}'])

    async def flaky(*a, **k):
        return next(replies)

    async def no_wait(*a, **k):
        return None

    monkeypatch.setattr(ev, "complete", flaky)
    monkeypatch.setattr(ev.asyncio, "sleep", no_wait)
    v = asyncio.run(ev.judge("m", {"question": "q", "reference": "r"}, [], "a"))
    assert (v["correctness"], v["faithfulness"]) == (5, 4)


def test_flaky_questions_lists_only_changing_verdicts(ev):
    def run(*verdicts):
        return {"rows": [{"id": k, "pass": v} for k, v in verdicts]}
    runs = [run(("a", True), ("b", True), ("c", False), ("d", True)),
            run(("a", True), ("b", False), ("c", False), ("d", None)),     # d: judge failed, not a verdict
            run(("a", True), ("b", True), ("c", False), ("d", True))]
    assert ev.flaky_questions(runs) == {"b": (2, 3)}