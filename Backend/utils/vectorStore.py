import os
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")   # turns off Chroma's anonymous usage reporting (must be set before chromadb is imported)

import re
from functools import lru_cache

import chromadb
import numpy as np
from sentence_transformers import SentenceTransformer

embedding_model = SentenceTransformer("all-MiniLM-L6-v2")

RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
RRF_K = 60  # standard reciprocal-rank-fusion constant

_reranker = None
_INDEX_CACHE_MAX = 16          # documents kept in memory (a few MB each)
_index_cache: dict = {}


# ── Chroma ────────────────────────────────────────────────

@lru_cache(maxsize=1)
def get_chroma_client(persist_dir: str) -> chromadb.PersistentClient:
    # cached: one client per process instead of one per request
    return chromadb.PersistentClient(path=persist_dir)


def create_collection(client, collection: str):
    """Each uploaded document gets its own ChromaDB collection."""
    return client.get_or_create_collection(
        name=collection,
        metadata={"hnsw:space": "cosine"},
    )


def embed_store(chunks: list[dict], collection, doc_id: str, batch_size: int = 256):
    """Embed chunks (normalized vectors) and store them with page metadata."""
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start:start + batch_size]
        texts = [c["text"] for c in batch]
        embeddings = embedding_model.encode(
            texts, batch_size=64, normalize_embeddings=True
        ).tolist()
        collection.add(
            documents=texts,
            embeddings=embeddings,
            ids=[f"{doc_id}:{c['chunk_idx']}" for c in batch],
            metadatas=[
                {"doc_id": doc_id, "chunk_idx": c["chunk_idx"], "page": c["page"]}
                for c in batch
            ],
        )
    _index_cache.pop(collection.name, None)


def del_collection(client, collection_name: str):
    _index_cache.pop(collection_name, None)
    try:
        client.delete_collection(name=collection_name)
    except Exception:
        pass


# ── Helpers ───────────────────────────────────────────────

def _tokenize(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def _chunk(doc: str, meta: dict, distance, **extra) -> dict:
    return {
        "text": doc,
        "page": meta.get("page", 0),
        "chunk_idx": meta.get("chunk_idx", 0),
        "distance": distance,
        **extra,
    }


def _mmr(query_vec: np.ndarray, cand_vecs: np.ndarray, k: int, lam: float) -> list[int]:
    """Maximal Marginal Relevance over L2-normalized vectors."""
    sim_q = cand_vecs @ query_vec
    selected: list[int] = []
    remaining = list(range(len(cand_vecs)))

    while remaining and len(selected) < k:
        if not selected:
            best = max(remaining, key=lambda i: sim_q[i])
        else:
            best = max(
                remaining,
                key=lambda i: lam * sim_q[i]
                - (1 - lam) * max(float(cand_vecs[i] @ cand_vecs[j]) for j in selected),
            )
        selected.append(best)
        remaining.remove(best)
    return selected


def _get_index(collection) -> dict:
    """
    Everything needed to search ONE document, kept in memory and rebuilt only when the chunk count changes:
    chunk texts + metadata, their vectors, and the BM25 keyword index.

    Search is EXACT: cosine distance to every chunk with numpy. Chroma's approximate (HNSW) search was
    measured to return different results for the same data on this project (it sometimes missed the true
    nearest chunk), and a document has hundreds to a few thousand chunks, where exact search is both
    correct and faster. Chroma is still the persistent store; it just is not used to rank.
    """
    count = collection.count()
    entry = _index_cache.get(collection.name)
    if entry and entry["count"] == count:
        return entry

    from rank_bm25 import BM25Okapi

    data = collection.get(include=["documents", "metadatas", "embeddings"])
    ids = data["ids"]
    entry = {
        "count": count,
        "ids": ids,
        "docs": data["documents"],
        "metas": data["metadatas"],
        "emb": np.asarray(data["embeddings"], dtype=np.float32).reshape(len(ids), -1),
        "bm25": BM25Okapi([_tokenize(d) for d in data["documents"]]),
        "pos": {m["chunk_idx"]: i for i, m in enumerate(data["metadatas"])},
    }
    while len(_index_cache) >= _INDEX_CACHE_MAX:
        _index_cache.pop(next(iter(_index_cache)))
    _index_cache[collection.name] = entry
    return entry


def _get_reranker():
    global _reranker
    if _reranker is None:
        from sentence_transformers import CrossEncoder
        _reranker = CrossEncoder(RERANK_MODEL)
    return _reranker


# ── Retrieval strategies (all exact) ──────────────────────

def _vector_candidates(q, idx, dists, n, top_k, max_distance, mmr_lambda) -> list[dict]:
    """Nearest chunks -> distance cutoff -> MMR diversity selection."""
    order = np.argsort(dists, kind="stable")[:n]
    nearest = float(dists[order[0]])
    keep = [int(i) for i in order if dists[i] <= max_distance]
    if not keep:
        return []

    sel = _mmr(q, idx["emb"][keep], top_k, mmr_lambda)
    return [_chunk(idx["docs"][keep[j]], idx["metas"][keep[j]], float(dists[keep[j]]), nearest=nearest) for j in sel]


def _hybrid_candidates(query, idx, dists, n) -> list[dict]:
    """
    Vector search + BM25 keyword search, merged with reciprocal rank fusion.
    Keyword search catches exact terms (section numbers, names, IDs) that
    embeddings blur; vector search catches paraphrases keywords miss.
    """
    order = np.argsort(dists, kind="stable")[:n]
    nearest = float(dists[order[0]])        # closest chunk by meaning, whatever the keyword fusion ranks first

    fused: dict[str, dict] = {}
    for rank, i in enumerate(order, start=1):
        fused[idx["ids"][i]] = _chunk(idx["docs"][i], idx["metas"][i], float(dists[i]),
                                      rrf=1 / (RRF_K + rank), nearest=nearest)

    scores = idx["bm25"].get_scores(_tokenize(query))
    rank = 0
    for i in np.argsort(-scores, kind="stable")[:n]:
        if scores[i] <= 0:
            break
        rank += 1
        cid, add = idx["ids"][i], 1 / (RRF_K + rank)
        if cid in fused:
            fused[cid]["rrf"] += add
        else:
            fused[cid] = _chunk(idx["docs"][i], idx["metas"][i], float(dists[i]), rrf=add, nearest=nearest)

    # equal fusion scores are common (rank 1 of one list ties rank 1 of the other): break ties by closeness in
    # meaning, then by position, so the order is fixed and never depends on dict or hash order
    return sorted(fused.values(), key=lambda c: (-c["rrf"], c["distance"], c["page"], c["chunk_idx"]))


def _rerank(query: str, cands: list[dict], min_rerank) -> list[dict]:
    """Cross-encoder reads (question, chunk) together: slower but far more precise."""
    if not cands:
        return cands
    scores = _get_reranker().predict([(query, c["text"]) for c in cands])
    for c, s in zip(cands, scores):
        c["rerank"] = float(s)
    cands = sorted(cands, key=lambda c: c["rerank"], reverse=True)
    if min_rerank is not None:
        cands = [c for c in cands if c["rerank"] >= min_rerank]
    return cands


def _add_neighbors(idx, dists, chunks: list[dict], radius: int, top_n: int = 2) -> list[dict]:
    """
    "Small to big": a list or a section often continues in the chunk right after the best hit
    (even on the next page). Add the chunks next to the `top_n` best hits so the model sees the rest.
    """
    if not chunks:
        return chunks
    have = {c["chunk_idx"] for c in chunks}
    want = sorted({
        j
        for c in chunks[:top_n]
        for d in range(1, radius + 1)
        for j in (c["chunk_idx"] - d, c["chunk_idx"] + d)
        if j in idx["pos"] and j not in have
    })
    nearest = chunks[0].get("nearest")
    extra = [_chunk(idx["docs"][idx["pos"][j]], idx["metas"][idx["pos"][j]], float(dists[idx["pos"][j]]),
                    nearest=nearest, neighbor=True) for j in want]
    return chunks + extra


# ── Public entry point ────────────────────────────────────

def retrieve_chunks(
    query: str,
    collection,
    top_k: int = 5,
    fetch_k: int = 20,
    max_distance: float = 0.8,
    mmr_lambda: float = 0.7,
    hybrid: bool = False,
    rerank: bool = False,
    min_rerank: float | None = None,
    doc_order: bool = True,
    neighbors: int = 0,
) -> list[dict]:
    """
    Returns [{"text", "page", "chunk_idx", "distance", "nearest", ...}].

    hybrid=False : vector search + distance cutoff + MMR   (max_distance, mmr_lambda)
    hybrid=True  : vector + BM25 fused with RRF            (no distance cutoff)
    rerank=True  : (hybrid only) cross-encoder re-scores the fused candidates;
                   min_rerank drops weak matches
    doc_order    : True -> sorted by page for the LLM; False -> best-first (used by evals)
    neighbors    : >0 -> also return the chunks next to the 2 best hits (lists that continue, even on the next page)

    Every chunk carries `nearest`: distance of the closest chunk in the whole document to this question.
    """
    total = collection.count()
    if total == 0:
        return []
    n = min(fetch_k, total)
    q = embedding_model.encode([query], normalize_embeddings=True)[0].astype(np.float32)

    idx = _get_index(collection)
    dists = np.maximum(1.0 - idx["emb"] @ q, 0.0)       # cosine distance to every chunk

    if hybrid:
        cands = _hybrid_candidates(query, idx, dists, n)
        if rerank:
            cands = _rerank(query, cands, min_rerank)
        out = cands[:top_k]
    else:
        out = _vector_candidates(q, idx, dists, n, top_k, max_distance, mmr_lambda)

    if neighbors > 0:
        out = _add_neighbors(idx, dists, out, neighbors)

    if doc_order:
        out.sort(key=lambda c: (c["page"], c["chunk_idx"]))
    return out


def get_page_chunks(collection, page: int) -> list[dict]:
    """All stored chunks of one page, in reading order (used by the agent's get_page tool)."""
    data = collection.get(where={"page": page}, include=["documents", "metadatas"])
    items = sorted(zip(data["documents"], data["metadatas"]), key=lambda x: x[1].get("chunk_idx", 0))
    return [_chunk(d, m, 0.0) for d, m in items]